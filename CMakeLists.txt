cmake_minimum_required(VERSION 3.16)
project(trading_bot VERSION 0.1.0 LANGUAGES C)
set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS OFF)
include(CTest)
option(TB_SANITIZE "Enable address and undefined behavior sanitizers" OFF)
if(TB_SANITIZE AND CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
  add_compile_options(-fsanitize=address,undefined -fno-omit-frame-pointer -fno-pie)
  add_link_options(-fsanitize=address,undefined -no-pie)
endif()
add_library(trading_bot_core STATIC src/runtime/status.c src/market/quote.c src/market/indicators.c src/market/observation.c)
target_link_libraries(trading_bot_core PUBLIC m)
target_include_directories(trading_bot_core PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(trading_bot_core PRIVATE -Wall -Wextra -Wpedantic -Werror)
endif()
add_executable(trading_bot src/app/main.c)
target_link_libraries(trading_bot PRIVATE trading_bot_core)
if(BUILD_TESTING)
  add_executable(test_core tests/unit/test_core.c)
  target_link_libraries(test_core PRIVATE trading_bot_core)
  add_test(NAME core_contracts COMMAND test_core)
  add_executable(test_indicators tests/unit/indicator_test.c)
  target_link_libraries(test_indicators PRIVATE trading_bot_core)
  target_compile_options(test_indicators PRIVATE -UNDEBUG)
  add_test(NAME indicator_contracts COMMAND test_indicators)
  add_executable(test_observation tests/unit/observation_test.c)
  target_link_libraries(test_observation PRIVATE trading_bot_core)
  target_compile_options(test_observation PRIVATE -UNDEBUG)
  add_test(NAME rolling_observation COMMAND test_observation)
  add_test(NAME runtime_status COMMAND trading_bot --status)
  set_tests_properties(runtime_status PROPERTIES PASS_REGULAR_EXPRESSION "PRODUCTION_HOLD;orders_authorized=false")
  add_test(NAME live_refused COMMAND trading_bot --live)
  set_tests_properties(live_refused PROPERTIES WILL_FAIL TRUE)
  add_test(NAME default_refused COMMAND trading_bot)
  set_tests_properties(default_refused PROPERTIES WILL_FAIL TRUE)
endif()

# Dev-only candidate modules. The stable executable never links this target.
option(TB_BUILD_SHADOW "Build native shadow candidate and regression tests" ON)
if(TB_BUILD_SHADOW)
  find_package(OpenSSL REQUIRED COMPONENTS Crypto)
  find_package(Threads REQUIRED)
  add_library(tb_shadow STATIC src/runtime/shadow_runtime.c src/runtime/observed_shadow.c)
  target_include_directories(tb_shadow PUBLIC
    src/runtime src/market src/nn src/strategy src/risk src/memory)
  target_compile_definitions(tb_shadow PUBLIC _POSIX_C_SOURCE=200809L)
  target_link_libraries(tb_shadow PUBLIC trading_bot_core OpenSSL::Crypto Threads::Threads m)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_shadow PUBLIC -Wall -Wextra -Werror -Wno-misleading-indentation -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    foreach(name nn_router model_gate settlement_journal hierarchy simd_infer shadow_bridge replay_builder portfolio_guard)
      add_executable(test_${name} tests/unit/${name}_test.c)
      target_include_directories(test_${name} PRIVATE training/native)
      target_link_libraries(test_${name} PRIVATE tb_shadow)
      target_compile_options(test_${name} PRIVATE -UNDEBUG)
      add_test(NAME ${name} COMMAND test_${name})
    endforeach()
    add_executable(test_shadow_integration tests/integration/integration_test.c)
    target_include_directories(test_shadow_integration PRIVATE training/native)
    target_link_libraries(test_shadow_integration PRIVATE tb_shadow)
    target_compile_options(test_shadow_integration PRIVATE -UNDEBUG)
    add_test(NAME shadow_integration COMMAND test_shadow_integration)
    add_executable(test_observed_shadow tests/integration/observed_shadow_test.c)
    target_link_libraries(test_observed_shadow PRIVATE tb_shadow)
    target_compile_options(test_observed_shadow PRIVATE -UNDEBUG)
    add_test(NAME observed_shadow COMMAND test_observed_shadow)
  endif()
endif()

# Independent parity against the frozen R180 research observer, dev only.
if(BUILD_TESTING)
  find_program(TB_NODE node)
  if(TB_NODE)
    add_executable(indicator_dump tests/integration/indicator_dump.c)
    target_link_libraries(indicator_dump PRIVATE trading_bot_core)
    add_test(NAME indicator_r180_parity COMMAND "${TB_NODE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/integration/indicator_parity.mjs" $<TARGET_FILE:indicator_dump>)
  endif()
endif()

# A168A trading-side durable profitability ledger; not yet wired to HyperROOT.
if(TB_BUILD_SHADOW)
  add_library(tb_profit_ledger STATIC src/memory/profit_ledger.c)
  target_include_directories(tb_profit_ledger PUBLIC src/memory)
  target_link_libraries(tb_profit_ledger PUBLIC m)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_profit_ledger PRIVATE -Wall -Wextra -Wpedantic -Werror)
  endif()
  if(BUILD_TESTING)
    add_executable(test_profit_ledger tests/unit/profit_ledger_test.c)
    target_link_libraries(test_profit_ledger PRIVATE tb_profit_ledger)
    target_compile_options(test_profit_ledger PRIVATE -UNDEBUG)
    add_test(NAME profit_ledger COMMAND test_profit_ledger)
  endif()
endif()

# A168B: immutable trading-side identity catalog and ledger binding.
if(TB_BUILD_SHADOW)
  add_library(tb_profit_registry STATIC src/memory/profit_registry.c src/memory/registry_router.c)
  target_link_libraries(tb_profit_registry PUBLIC tb_profit_ledger tb_shadow)
  if(BUILD_TESTING)
    add_executable(test_profit_registry tests/unit/profit_registry_test.c)
    target_link_libraries(test_profit_registry PRIVATE tb_profit_registry)
    target_compile_options(test_profit_registry PRIVATE -UNDEBUG)
    add_test(NAME profit_registry COMMAND test_profit_registry)
    add_executable(test_profit_growth tests/unit/profit_growth_test.c)
    target_link_libraries(test_profit_growth PRIVATE tb_profit_registry)
    target_compile_options(test_profit_growth PRIVATE -UNDEBUG)
    add_test(NAME profit_growth COMMAND test_profit_growth)
  endif()
endif()

# A168D: signed identity manifest and serialized registry-backed shadow path.
if(TB_BUILD_SHADOW)
  add_library(tb_registry_shadow STATIC src/runtime/registry_shadow.c)
  target_link_libraries(tb_registry_shadow PUBLIC tb_profit_registry)
  if(BUILD_TESTING)
    add_executable(test_registry_shadow tests/integration/registry_shadow_test.c)
    target_link_libraries(test_registry_shadow PRIVATE tb_registry_shadow)
    target_compile_options(test_registry_shadow PRIVATE -UNDEBUG)
    add_test(NAME registry_shadow COMMAND test_registry_shadow)
  endif()
endif()

# A169A: immutable signed model bank, separate from broker execution.
if(TB_BUILD_SHADOW)
  add_library(tb_model_bank STATIC src/nn/model_bank.c)
  target_link_libraries(tb_model_bank PUBLIC tb_shadow)
  if(BUILD_TESTING)
    add_executable(test_model_bank tests/unit/model_bank_test.c)
    target_link_libraries(test_model_bank PRIVATE tb_model_bank)
    target_compile_options(test_model_bank PRIVATE -UNDEBUG)
    add_test(NAME model_bank COMMAND test_model_bank)
  endif()
endif()

# A169A.2: asset-independent mathematical ratios, new ABI; dev-only.
if(TB_BUILD_SHADOW)
  add_library(tb_ratios STATIC src/market/ratios.c)
  target_link_libraries(tb_ratios PUBLIC trading_bot_core)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_ratios PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_ratios tests/unit/ratios_test.c)
    target_link_libraries(test_ratios PRIVATE tb_ratios)
    target_compile_options(test_ratios PRIVATE -UNDEBUG)
    add_test(NAME mathematical_ratios COMMAND test_ratios)
  endif()
endif()

# A169A.3b.1: canonical ratio payload. Optional explicit native development dependency.
if(TB_BUILD_SHADOW)
  add_library(tb_ratio_wire STATIC src/market/ratio_wire.c)
  target_link_libraries(tb_ratio_wire PUBLIC tb_ratios)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_ratio_wire PRIVATE -Wall -Wextra -Wpedantic -Werror -Wno-misleading-indentation)
  endif()
  set(TB_HYPERROOT_DEV "" CACHE PATH "Local checkout of pinned HyperROOT development revision")
  if(BUILD_TESTING)
    add_executable(test_ratio_wire tests/unit/ratio_wire_test.c)
    target_link_libraries(test_ratio_wire PRIVATE tb_ratio_wire)
    target_compile_options(test_ratio_wire PRIVATE -UNDEBUG)
    add_test(NAME ratio_wire COMMAND test_ratio_wire)
    if(TB_HYPERROOT_DEV)
      add_executable(test_ratio_backing tests/integration/ratio_backing_test.c
        "${TB_HYPERROOT_DEV}/src/foundation/hr_node_backing.c")
      target_include_directories(test_ratio_backing PRIVATE "${TB_HYPERROOT_DEV}/include")
      target_link_libraries(test_ratio_backing PRIVATE tb_ratio_wire)
      target_compile_options(test_ratio_backing PRIVATE -UNDEBUG)
      add_test(NAME ratio_backing COMMAND test_ratio_backing)
    endif()
  endif()
endif()

# A169A.3b.2: native allocation/reconstruction integration against explicit pinned checkout.
if(TB_BUILD_SHADOW AND BUILD_TESTING AND TB_HYPERROOT_DEV)
  add_executable(test_ratio_node_store tests/integration/ratio_node_store_test.c
    "${TB_HYPERROOT_DEV}/src/foundation/hr_node_store.c"
    "${TB_HYPERROOT_DEV}/src/foundation/hr_node_backing.c"
    "${TB_HYPERROOT_DEV}/src/foundation/hr_unattached_node.c"
    "${TB_HYPERROOT_DEV}/src/foundation/hr_arena.c"
    "${TB_HYPERROOT_DEV}/src/identity/hr_identity.c"
    "${TB_HYPERROOT_DEV}/src/descriptors/hr_descriptor.c"
    "${TB_HYPERROOT_DEV}/src/realization/hr_realization.c")
  target_include_directories(test_ratio_node_store PRIVATE "${TB_HYPERROOT_DEV}/include")
  target_link_libraries(test_ratio_node_store PRIVATE tb_ratio_wire)
  target_compile_options(test_ratio_node_store PRIVATE -UNDEBUG)
  add_test(NAME ratio_native_node_recovery COMMAND test_ratio_node_store)
endif()

# A169A.4: attached-membership mathematical matching, explicit native dependency.
if(TB_BUILD_SHADOW AND BUILD_TESTING AND TB_HYPERROOT_DEV)
  add_executable(test_ratio_match tests/integration/ratio_match_test.c
    src/memory/ratio_match.c
    "${TB_HYPERROOT_DEV}/src/foundation/hr_node_store.c"
    "${TB_HYPERROOT_DEV}/src/foundation/hr_node_backing.c"
    "${TB_HYPERROOT_DEV}/src/foundation/hr_unattached_node.c"
    "${TB_HYPERROOT_DEV}/src/foundation/hr_arena.c"
    "${TB_HYPERROOT_DEV}/src/identity/hr_identity.c"
    "${TB_HYPERROOT_DEV}/src/descriptors/hr_descriptor.c"
    "${TB_HYPERROOT_DEV}/src/realization/hr_realization.c")
  target_include_directories(test_ratio_match PRIVATE "${TB_HYPERROOT_DEV}/include")
  target_link_libraries(test_ratio_match PRIVATE tb_ratio_wire)
  target_compile_options(test_ratio_match PRIVATE -UNDEBUG)
  add_test(NAME ratio_attached_lookup COMMAND test_ratio_match)
endif()

# A169A.5: native committed membership and settlement integration.
if(TB_BUILD_SHADOW AND BUILD_TESTING AND TB_HYPERROOT_DEV)
  add_executable(test_ratio_forest tests/integration/ratio_forest_test.c
    src/memory/ratio_match.c src/memory/ratio_forest.c
    "${TB_HYPERROOT_DEV}/src/foundation/hr_node_forest.c"
    "${TB_HYPERROOT_DEV}/src/foundation/hr_node_store.c"
    "${TB_HYPERROOT_DEV}/src/foundation/hr_node_backing.c"
    "${TB_HYPERROOT_DEV}/src/foundation/hr_unattached_node.c"
    "${TB_HYPERROOT_DEV}/src/foundation/hr_arena.c"
    "${TB_HYPERROOT_DEV}/src/identity/hr_identity.c"
    "${TB_HYPERROOT_DEV}/src/descriptors/hr_descriptor.c"
    "${TB_HYPERROOT_DEV}/src/realization/hr_realization.c")
  target_include_directories(test_ratio_forest PRIVATE "${TB_HYPERROOT_DEV}/include")
  target_link_libraries(test_ratio_forest PRIVATE tb_ratio_wire)
  target_compile_options(test_ratio_forest PRIVATE -UNDEBUG)
  add_test(NAME ratio_native_profitable_membership COMMAND test_ratio_forest)
endif()

# A169A.6: asset-independent six-layer mathematical expert reference.
if(TB_BUILD_SHADOW)
  add_library(tb_math_experts STATIC src/nn/math_experts.c)
  target_link_libraries(tb_math_experts PUBLIC tb_ratio_wire)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_math_experts PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_math_experts tests/unit/math_experts_test.c)
    target_link_libraries(test_math_experts PRIVATE tb_math_experts)
    target_compile_options(test_math_experts PRIVATE -UNDEBUG)
    add_test(NAME mathematical_expert_bank COMMAND test_math_experts)
  endif()
endif()

# A169A.7: atomic market-entry Trading Consultant (development only).
if(TB_BUILD_SHADOW)
  add_library(tb_consultant STATIC src/nn/consultant.c)
  target_link_libraries(tb_consultant PUBLIC tb_math_experts)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_consultant PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_consultant tests/unit/consultant_test.c)
    target_link_libraries(test_consultant PRIVATE tb_consultant)
    target_compile_options(test_consultant PRIVATE -UNDEBUG)
    add_test(NAME atomic_trading_consultant COMMAND test_consultant)
  endif()
endif()

# A169A.8: parallel observation/label contract, native committed HF-X first.
if(TB_BUILD_SHADOW AND BUILD_TESTING AND TB_HYPERROOT_DEV)
  add_executable(test_adaptive_observer tests/integration/adaptive_observer_test.c
    src/nn/adaptive_observer.c src/memory/ratio_match.c src/memory/ratio_forest.c
    "${TB_HYPERROOT_DEV}/src/foundation/hr_node_forest.c"
    "${TB_HYPERROOT_DEV}/src/foundation/hr_node_store.c"
    "${TB_HYPERROOT_DEV}/src/foundation/hr_node_backing.c"
    "${TB_HYPERROOT_DEV}/src/foundation/hr_unattached_node.c"
    "${TB_HYPERROOT_DEV}/src/foundation/hr_arena.c"
    "${TB_HYPERROOT_DEV}/src/identity/hr_identity.c"
    "${TB_HYPERROOT_DEV}/src/descriptors/hr_descriptor.c"
    "${TB_HYPERROOT_DEV}/src/realization/hr_realization.c")
  target_include_directories(test_adaptive_observer PRIVATE "${TB_HYPERROOT_DEV}/include")
  target_link_libraries(test_adaptive_observer PRIVATE tb_consultant)
  target_compile_options(test_adaptive_observer PRIVATE -UNDEBUG)
  add_test(NAME parallel_adaptive_observation COMMAND test_adaptive_observer)
endif()

# A169A.10a: continuous position consultant, development-only reference.
if(TB_BUILD_SHADOW)
  add_library(tb_position_consultant STATIC src/nn/position_consultant.c)
  target_link_libraries(tb_position_consultant PUBLIC tb_math_experts)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_position_consultant PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_position_consultant tests/unit/position_consultant_test.c)
    target_link_libraries(test_position_consultant PRIVATE tb_position_consultant)
    target_compile_options(test_position_consultant PRIVATE -UNDEBUG)
    add_test(NAME continuous_position_consultation COMMAND test_position_consultant)
  endif()
endif()

# A169A.11a.2a: isolated calendar-aware indicator qualification.
if(TB_BUILD_SHADOW AND BUILD_TESTING)
  add_executable(test_calendar_indicators tests/unit/calendar_indicators_test.c)
  target_link_libraries(test_calendar_indicators PRIVATE trading_bot_core)
  target_compile_options(test_calendar_indicators PRIVATE -UNDEBUG)
  add_test(NAME calendar_indicator_contracts COMMAND test_calendar_indicators)
endif()

# A169A.11a.2b: version-isolated calendar observation.
if(TB_BUILD_SHADOW)
  add_library(tb_calendar_observation STATIC src/market/calendar_observation.c)
  target_link_libraries(tb_calendar_observation PUBLIC tb_ratio_wire)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_calendar_observation PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_calendar_observation tests/unit/calendar_observation_test.c)
    target_link_libraries(test_calendar_observation PRIVATE tb_calendar_observation)
    target_compile_options(test_calendar_observation PRIVATE -UNDEBUG)
    add_test(NAME calendar_observation_contracts COMMAND test_calendar_observation)
  endif()
endif()

# A169A.12a: independent behavioral benchmark, shadow development only.
if(TB_BUILD_SHADOW)
  add_library(tb_behavior_benchmark STATIC src/risk/behavior_benchmark.c)
  target_include_directories(tb_behavior_benchmark PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
  target_link_libraries(tb_behavior_benchmark PUBLIC m)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_behavior_benchmark PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_behavior_benchmark tests/unit/behavior_benchmark_test.c)
    target_link_libraries(test_behavior_benchmark PRIVATE tb_behavior_benchmark)
    target_compile_options(test_behavior_benchmark PRIVATE -UNDEBUG)
    add_test(NAME behavior_benchmark_contracts COMMAND test_behavior_benchmark)
  endif()
endif()

# A169A.12b: deterministic exact-knot behavior discrepancy.
if(TARGET tb_behavior_benchmark)
  add_library(tb_behavior_discrepancy STATIC src/risk/behavior_discrepancy.c)
  target_link_libraries(tb_behavior_discrepancy PUBLIC tb_behavior_benchmark)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_behavior_discrepancy PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_behavior_discrepancy tests/unit/behavior_discrepancy_test.c)
    target_link_libraries(test_behavior_discrepancy PRIVATE tb_behavior_discrepancy)
    target_compile_options(test_behavior_discrepancy PRIVATE -UNDEBUG)
    add_test(NAME behavior_discrepancy_contracts COMMAND test_behavior_discrepancy)
  endif()
endif()

# A169A.12c: research-only protective intents.
if(TARGET tb_behavior_discrepancy)
  add_library(tb_behavior_protection STATIC src/risk/behavior_protection.c)
  target_link_libraries(tb_behavior_protection PUBLIC tb_behavior_discrepancy)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_behavior_protection PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_behavior_protection tests/unit/behavior_protection_test.c)
    target_link_libraries(test_behavior_protection PRIVATE tb_behavior_protection)
    target_compile_options(test_behavior_protection PRIVATE -UNDEBUG)
    add_test(NAME behavior_protection_contracts COMMAND test_behavior_protection)
  endif()
endif()

# A169A.12d: common mandatory guard and explicit arbitration.
if(TARGET tb_behavior_protection AND TARGET tb_position_consultant)
  add_library(tb_behavior_router STATIC src/risk/behavior_router.c)
  target_link_libraries(tb_behavior_router PUBLIC tb_behavior_protection tb_position_consultant)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_behavior_router PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_behavior_router tests/unit/behavior_router_test.c)
    target_link_libraries(test_behavior_router PRIVATE tb_behavior_router)
    target_compile_options(test_behavior_router PRIVATE -UNDEBUG)
    add_test(NAME behavior_router_contracts COMMAND test_behavior_router)
  endif()
endif()

# A169A.12e: actual calendar bar replay clock, no closure-spanning forecast.
if(TARGET tb_behavior_discrepancy AND TARGET tb_calendar_observation)
  add_library(tb_behavior_replay STATIC src/risk/behavior_replay.c)
  target_link_libraries(tb_behavior_replay PUBLIC tb_behavior_discrepancy tb_calendar_observation)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_behavior_replay PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_behavior_replay tests/unit/behavior_replay_test.c)
    target_link_libraries(test_behavior_replay PRIVATE tb_behavior_replay)
    target_compile_options(test_behavior_replay PRIVATE -UNDEBUG)
    add_test(NAME behavior_replay_contracts COMMAND test_behavior_replay)
  endif()
endif()
