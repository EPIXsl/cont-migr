// Синтетическое приложение профиля 2: нативные вычисления на CPU с OpenMP.
// Проверяет: glibc, libm, libgcc_s, libstdc++, libgomp; ограничение числа потоков
// через OMP_NUM_THREADS; детерминированный результат и код возврата.
#include <cstdio>
#include <vector>
#include <omp.h>

int main() {
    const int n = 512;
    std::vector<double> a(static_cast<size_t>(n) * n, 1.0);
    std::vector<double> b(static_cast<size_t>(n) * n, 2.0);
    std::vector<double> c(static_cast<size_t>(n) * n, 0.0);
    int threads = 0;

    #pragma omp parallel
    {
        #pragma omp single nowait
        threads = omp_get_num_threads();

        #pragma omp for
        for (int i = 0; i < n; ++i) {
            for (int j = 0; j < n; ++j) {
                double sum = 0.0;
                for (int k = 0; k < n; ++k) {
                    sum += a[static_cast<size_t>(i) * n + k] * b[static_cast<size_t>(k) * n + j];
                }
                c[static_cast<size_t>(i) * n + j] = sum;
            }
        }
    }

    double checksum = 0.0;
    for (double v : c) {
        checksum += v;
    }
    // Ожидаемое значение: n * n * n * 2.0 = 268435456 при n = 512.
    std::printf("n=%d threads=%d checksum=%.0f\n", n, threads, checksum);
    return 0;
}
