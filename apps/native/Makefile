# Непроверенный пример из учебного комплекта.
# Сборка требует g++ и make только на этапе build; в runtime они не нужны.
CXX ?= g++
CXXFLAGS ?= -O2 -std=c++17 -Wall -Wextra -fopenmp
LDFLAGS ?= -fopenmp

app2_native_cpu: main.cpp
	$(CXX) $(CXXFLAGS) -o $@ main.cpp $(LDFLAGS)

clean:
	rm -f app2_native_cpu

.PHONY: clean
