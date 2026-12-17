#include <iostream>

#include "asb/cli.hpp"

#ifdef _WIN32

#ifndef NOMINMAX
#define NOMINMAX
#endif

#include <windows.h>
#include <shellapi.h>

#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace {

bool wide_to_utf8(const wchar_t* input, std::string& output) {
    if (input == nullptr) {
        return false;
    }

    const int required_size = WideCharToMultiByte(
        CP_UTF8,
        WC_ERR_INVALID_CHARS,
        input,
        -1,
        nullptr,
        0,
        nullptr,
        nullptr
    );

    if (required_size <= 0) {
        return false;
    }

    std::vector<char> buffer(
        static_cast<std::size_t>(required_size)
    );

    const int converted_size = WideCharToMultiByte(
        CP_UTF8,
        WC_ERR_INVALID_CHARS,
        input,
        -1,
        buffer.data(),
        required_size,
        nullptr,
        nullptr
    );

    if (converted_size <= 0) {
        return false;
    }

    output.assign(buffer.data());
    return true;
}

}  // namespace

#endif

int main(int argc, char* argv[]) {

#ifdef _WIN32

    static_cast<void>(argc);
    static_cast<void>(argv);

    int wide_argc = 0;

    LPWSTR* wide_argv = CommandLineToArgvW(
        GetCommandLineW(),
        &wide_argc
    );

    if (wide_argv == nullptr) {
        std::cerr << "Failed to read Windows command-line arguments.\n";
        return 1;
    }

    std::vector<std::string> utf8_arguments;
    utf8_arguments.reserve(static_cast<std::size_t>(wide_argc));

    for (int i = 0; i < wide_argc; ++i) {
        std::string argument;

        if (!wide_to_utf8(wide_argv[i], argument)) {
            LocalFree(wide_argv);
            std::cerr << "Failed to convert command-line argument to UTF-8.\n";
            return 1;
        }

        utf8_arguments.push_back(std::move(argument));
    }

    LocalFree(wide_argv);

    std::vector<char*> utf8_argv;
    utf8_argv.reserve(utf8_arguments.size());

    for (std::string& argument : utf8_arguments) {
        utf8_argv.push_back(argument.data());
    }

    return asb::run_cli(
        static_cast<int>(utf8_argv.size()),
        utf8_argv.data(),
        std::cout,
        std::cerr
    );

#else

    return asb::run_cli(argc, argv, std::cout, std::cerr);

#endif
}