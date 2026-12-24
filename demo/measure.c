/* Use the same timing window, warmup and checks as the project benchmark.
 * Select a single mode so uftrace can measure the uninstrumented baseline. */
#define main all_modes
#include "getpid_benchmark.c"
#undef main

int main(int argc, char **argv)
{
    if (argc != 4)
        return 2;
    if (strcmp(argv[1], "baseline") && strcmp(argv[1], "return"))
        return 2;
    return run(argv[1], atol(argv[2]), atoi(argv[3]));
}
