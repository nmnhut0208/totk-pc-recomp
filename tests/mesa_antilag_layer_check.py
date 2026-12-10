"""Check that reflex = auto turns on Mesa's Anti-Lag layer before the Vulkan instance is made.

Mesa ships AMD Anti-Lag 2 on RADV as the implicit layer VK_LAYER_MESA_anti_lag, which the loader enables only when
ENABLE_LAYER_MESA_ANTI_LAG=1 is in the environment. This compiles mesa_antilag_layer from runtime/vk_device.c into a
harness with a fake environment and settings, and checks when it sets the variable and when it leaves it alone.

    python tests/mesa_antilag_layer_check.py --cc path/to/clang
"""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent.parent
HARNESS = r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
static const char *reflex;
static char env_value[64];
static int env_set, set_calls;
static const char *cfg_value(const char *name) { assert(!strcmp(name, "TOTK_REFLEX")); return reflex; }
static size_t plat_getenv(const char *name, char *out, size_t cap) {
    assert(!strcmp(name, "ENABLE_LAYER_MESA_ANTI_LAG"));
    size_t n = env_set ? strlen(env_value) : 0;
    if (!n || n >= cap) return 0;
    memcpy(out, env_value, n + 1);
    return n;
}
static int plat_setenv(const char *name, const char *value) {
    assert(!strcmp(name, "ENABLE_LAYER_MESA_ANTI_LAG") && value);
    set_calls++;
    env_set = 1;
    snprintf(env_value, sizeof env_value, "%s", value);
    return 1;
}
PRODUCTION
static void run(const char *setting, const char *player_value) {
    reflex = setting;
    set_calls = 0;
    env_set = player_value != NULL;
    snprintf(env_value, sizeof env_value, "%s", player_value ? player_value : "");
    mesa_antilag_layer();
}
int main(void) {
#ifdef _WIN32
    run("auto", NULL); assert(set_calls == 0);   // the layer is Mesa's: Windows has nothing to turn on
#else
    run("auto", NULL); assert(set_calls == 1 && !strcmp(env_value, "1"));
    run("auto", "");  assert(set_calls == 1 && !strcmp(env_value, "1"));   // empty counts as unset for the loader
#endif
    run("auto", "0"); assert(set_calls == 0 && !strcmp(env_value, "0"));   // the player's choice wins
    run("auto", "1"); assert(set_calls == 0);
    const char *others[] = {"off", "0", "on", "boost"};
    for (unsigned i = 0; i < sizeof others / sizeof *others; i++) { run(others[i], NULL); assert(set_calls == 0); }
    printf("mesa anti-lag layer: passed\n");
    return 0;
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cc", default=shutil.which("clang") or r"C:\msys64\ucrt64\bin\clang.exe")
    parser.add_argument("--source", type=Path, default=ROOT / "runtime/vk_device.c")
    args = parser.parse_args()
    source = args.source.read_text()
    start = source.index("static void mesa_antilag_layer(")
    end = source.index("static int create_instance(", start)
    (ROOT / "build").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="mesa-antilag-", dir=ROOT / "build") as directory:
        directory = Path(directory)
        path, exe = directory / "check.c", directory / "check.exe"
        path.write_text(HARNESS.replace("PRODUCTION", source[start:end]))
        subprocess.run([args.cc, "-std=c11", "-O2", "-Wall", "-Werror", str(path), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)


if __name__ == "__main__":
    main()
