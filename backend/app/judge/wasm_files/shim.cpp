// Linked into every C++ program that runs in the WebAssembly sandbox.
//
// 1. Out of memory. When the sandbox refuses to give a program more memory, malloc returns
//    NULL. These replacements for operator new print "std::bad_alloc" and stop, which the
//    judge reports as Memory Limit Exceeded (the same marker it looks for with g++).
// 2. Exceptions. WebAssembly here has no way to unwind the stack, so throw cannot work.
//    Code that contains throw still compiles and runs; actually throwing stops the program
//    with a clear message (reported as Runtime Error).

#include <cstddef>
#include <cstdlib>
#include <new>
#include <unistd.h>

namespace {

[[noreturn]] void stop(const char* message, std::size_t length) {
    write(2, message, length);
    std::abort();
}

#define STOP(text) stop(text, sizeof(text) - 1)

void* allocate(std::size_t size) {
    if (void* p = std::malloc(size ? size : 1)) return p;
    STOP("std::bad_alloc: the program ran out of memory\n");
}

void* allocate_aligned(std::size_t size, std::align_val_t align) {
    std::size_t alignment = static_cast<std::size_t>(align);
    if (alignment < sizeof(void*)) alignment = sizeof(void*);
    void* p = nullptr;
    if (posix_memalign(&p, alignment, size ? size : 1) == 0) return p;
    STOP("std::bad_alloc: the program ran out of memory\n");
}

}  // namespace

void* operator new(std::size_t n) { return allocate(n); }
void* operator new[](std::size_t n) { return allocate(n); }
void* operator new(std::size_t n, const std::nothrow_t&) noexcept { return std::malloc(n ? n : 1); }
void* operator new[](std::size_t n, const std::nothrow_t&) noexcept { return std::malloc(n ? n : 1); }
void* operator new(std::size_t n, std::align_val_t a) { return allocate_aligned(n, a); }
void* operator new[](std::size_t n, std::align_val_t a) { return allocate_aligned(n, a); }

void operator delete(void* p) noexcept { std::free(p); }
void operator delete[](void* p) noexcept { std::free(p); }
void operator delete(void* p, std::size_t) noexcept { std::free(p); }
void operator delete[](void* p, std::size_t) noexcept { std::free(p); }
void operator delete(void* p, std::align_val_t) noexcept { std::free(p); }
void operator delete[](void* p, std::align_val_t) noexcept { std::free(p); }
void operator delete(void* p, std::size_t, std::align_val_t) noexcept { std::free(p); }
void operator delete[](void* p, std::size_t, std::align_val_t) noexcept { std::free(p); }

extern "C" void* __cxa_allocate_exception(std::size_t n) noexcept { return allocate(n); }
extern "C" void __cxa_free_exception(void* p) noexcept { std::free(p); }
extern "C" [[noreturn]] void __cxa_throw(void*, void*, void (*)(void*)) {
    STOP("terminate called: the program threw a C++ exception, and exceptions are not "
         "supported in the WebAssembly sandbox\n");
}
