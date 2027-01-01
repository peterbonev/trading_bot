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
  add_executable(m1_frame_dump tools/m1_frame_dump.c)
  target_link_libraries(m1_frame_dump PRIVATE trading_bot_core)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(m1_frame_dump PRIVATE -Wall -Wextra -Wpedantic -Werror)
  endif()
  find_package(Python3 QUIET COMPONENTS Interpreter)
  if(Python3_Interpreter_FOUND)
    add_test(NAME m1_frame_dump_contracts COMMAND "${Python3_EXECUTABLE}"
      "${CMAKE_CURRENT_SOURCE_DIR}/tests/integration/m1_frame_dump_test.py"
      "$<TARGET_FILE:m1_frame_dump>"
      WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
  endif()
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

  # M10 read-only shadow service boundary: no broker/order-submission link graph.
  add_library(tb_shadow_service STATIC src/runtime/shadow_service.c
    src/runtime/shadow_journal.c src/runtime/shadow_replay.c)
  target_include_directories(tb_shadow_service PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
  target_link_libraries(tb_shadow_service PUBLIC tb_shadow m)
  add_executable(trading_bot_shadow src/app/shadow_main.c)
  target_link_libraries(trading_bot_shadow PRIVATE tb_shadow_service)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_shadow_service PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
    target_compile_options(trading_bot_shadow PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_shadow_service tests/unit/shadow_service_test.c)
    target_link_libraries(test_shadow_service PRIVATE tb_shadow_service)
    target_compile_options(test_shadow_service PRIVATE -UNDEBUG)
    add_test(NAME shadow_service_contracts COMMAND test_shadow_service)
    add_executable(test_shadow_journal tests/unit/shadow_journal_test.c)
    target_link_libraries(test_shadow_journal PRIVATE tb_shadow_service)
    target_compile_options(test_shadow_journal PRIVATE -UNDEBUG)
    add_test(NAME shadow_journal_contracts COMMAND test_shadow_journal)
    find_package(Python3 QUIET COMPONENTS Interpreter)
    if(Python3_Interpreter_FOUND)
      add_test(NAME shadow_service_cli_contracts COMMAND "${Python3_EXECUTABLE}"
        "${CMAKE_CURRENT_SOURCE_DIR}/tests/integration/shadow_service_cli_test.py"
        "$<TARGET_FILE:trading_bot_shadow>"
        WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
      add_test(NAME shadow_replay_cli_contracts COMMAND "${Python3_EXECUTABLE}"
        "${CMAKE_CURRENT_SOURCE_DIR}/tests/integration/shadow_replay_cli_test.py"
        "$<TARGET_FILE:trading_bot_shadow>"
        WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
      add_test(NAME m09_security_contracts COMMAND "${Python3_EXECUTABLE}"
        "${CMAKE_CURRENT_SOURCE_DIR}/scripts/m09_security_check.py"
        "--repo" "${CMAKE_CURRENT_SOURCE_DIR}"
        "--stable" "$<TARGET_FILE:trading_bot>"
        "--shadow" "$<TARGET_FILE:trading_bot_shadow>"
        WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
    endif()
  endif()
endif()

if(BUILD_TESTING)
  find_package(Python3 QUIET COMPONENTS Interpreter)
  if(Python3_Interpreter_FOUND)
    add_test(NAME m11_mock_lifecycle_contracts COMMAND "${Python3_EXECUTABLE}"
      -B -m unittest -v m11_mock_lifecycle_test
      WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/training")
    add_test(NAME ctrader_demo_mock_contracts COMMAND "${Python3_EXECUTABLE}"
      -B -m unittest -v ctrader_demo_adapter_test
      WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/training")
    add_test(NAME binance_public_acquisition_contracts COMMAND "${Python3_EXECUTABLE}"
      -B -m unittest -v binance_public_acquisition_test
      WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/training")
    add_test(NAME binance_multiday_contracts COMMAND "${Python3_EXECUTABLE}"
      -B -m unittest -v binance_multiday_test
      WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/training")
    add_test(NAME binance_corpus_certify_contracts COMMAND "${Python3_EXECUTABLE}"
      -B -m unittest -v binance_corpus_certify_test
      WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/training")
    add_test(NAME ctrader_data_only_contracts COMMAND "${Python3_EXECUTABLE}"
      -B -m unittest -v ctrader_async_router_test ctrader_data_only_test ctrader_readonly_collector_test
      ctrader_historical_sides_test ctrader_quote_state_test ctrader_local_plan_test
      ctrader_capture_review_test ctrader_campaign_manifest_test
      WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/training")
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

# M02.4 mathematical Fibonacci/harmonic geometry, dev-only research candidate.
if(TB_BUILD_SHADOW)
  add_library(tb_strategy_geometry STATIC src/strategy/strategy_geometry.c)
  target_include_directories(tb_strategy_geometry PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
  target_link_libraries(tb_strategy_geometry PUBLIC m)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_strategy_geometry PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_strategy_geometry tests/unit/strategy_geometry_test.c)
    target_link_libraries(test_strategy_geometry PRIVATE tb_strategy_geometry)
    target_compile_options(test_strategy_geometry PRIVATE -UNDEBUG)
    add_test(NAME strategy_geometry_contracts COMMAND test_strategy_geometry)
    find_package(Python3 QUIET COMPONENTS Interpreter)
    if(Python3_Interpreter_FOUND)
      add_executable(strategy_geometry_dump tests/integration/strategy_geometry_dump.c)
      target_link_libraries(strategy_geometry_dump PRIVATE tb_strategy_geometry)
      if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
        target_compile_options(strategy_geometry_dump PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
      endif()
      add_test(NAME strategy_geometry_python_parity COMMAND "${Python3_EXECUTABLE}"
        "${CMAKE_CURRENT_SOURCE_DIR}/training/strategy_geometry_parity_test.py"
        "$<TARGET_FILE:strategy_geometry_dump>"
        WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
    endif()
  endif()
endif()

# M02.5 causal Elliott impulse research kernel, dev-only.
if(TB_BUILD_SHADOW)
  add_library(tb_elliott_wave STATIC src/strategy/elliott_wave.c)
  target_include_directories(tb_elliott_wave PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
  target_link_libraries(tb_elliott_wave PUBLIC m)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_elliott_wave PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_elliott_wave tests/unit/elliott_wave_test.c)
    target_link_libraries(test_elliott_wave PRIVATE tb_elliott_wave)
    target_compile_options(test_elliott_wave PRIVATE -UNDEBUG)
    add_test(NAME elliott_wave_contracts COMMAND test_elliott_wave)
    find_package(Python3 QUIET COMPONENTS Interpreter)
    if(Python3_Interpreter_FOUND)
      add_executable(elliott_wave_dump tests/integration/elliott_wave_dump.c)
      target_link_libraries(elliott_wave_dump PRIVATE tb_elliott_wave)
      if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
        target_compile_options(elliott_wave_dump PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
      endif()
      add_test(NAME elliott_wave_python_parity COMMAND "${Python3_EXECUTABLE}"
        "${CMAKE_CURRENT_SOURCE_DIR}/training/elliott_wave_parity_test.py"
        "$<TARGET_FILE:elliott_wave_dump>"
        WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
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

# M02.6 causal five-bar pivot discovery and confirmation, dev-only.
if(TB_BUILD_SHADOW)
  add_library(tb_causal_pivot STATIC src/strategy/causal_pivot.c)
  target_include_directories(tb_causal_pivot PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
  target_link_libraries(tb_causal_pivot PUBLIC m)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_causal_pivot PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_causal_pivot tests/unit/causal_pivot_test.c)
    target_link_libraries(test_causal_pivot PRIVATE tb_causal_pivot tb_elliott_wave tb_strategy_geometry)
    target_compile_options(test_causal_pivot PRIVATE -UNDEBUG)
    add_test(NAME causal_pivot_contracts COMMAND test_causal_pivot)
    find_package(Python3 QUIET COMPONENTS Interpreter)
    if(Python3_Interpreter_FOUND)
      add_executable(causal_pivot_dump tests/integration/causal_pivot_dump.c)
      target_link_libraries(causal_pivot_dump PRIVATE tb_causal_pivot)
      if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
        target_compile_options(causal_pivot_dump PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
      endif()
      add_test(NAME causal_pivot_python_parity COMMAND "${Python3_EXECUTABLE}"
        "${CMAKE_CURRENT_SOURCE_DIR}/training/causal_pivot_parity_test.py"
        "$<TARGET_FILE:causal_pivot_dump>"
        WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
    endif()
  endif()
endif()

# M02.7 canonical strategy ontology and deterministic deduplication, dev-only.
if(TB_BUILD_SHADOW)
  add_library(tb_strategy_ontology STATIC src/strategy/strategy_ontology.c)
  target_include_directories(tb_strategy_ontology PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
  target_link_libraries(tb_strategy_ontology PUBLIC tb_volatility_normalization m)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_strategy_ontology PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_strategy_ontology tests/unit/strategy_ontology_test.c)
    target_link_libraries(test_strategy_ontology PRIVATE tb_strategy_ontology tb_strategy_geometry tb_elliott_wave)
    target_compile_options(test_strategy_ontology PRIVATE -UNDEBUG)
    add_test(NAME strategy_ontology_contracts COMMAND test_strategy_ontology)
    add_executable(test_strategy_extension tests/unit/strategy_extension_test.c)
    target_link_libraries(test_strategy_extension PRIVATE tb_strategy_ontology)
    target_compile_options(test_strategy_extension PRIVATE -UNDEBUG)
    add_test(NAME strategy_extension_contracts COMMAND test_strategy_extension)
    find_package(Python3 QUIET COMPONENTS Interpreter)
    if(Python3_Interpreter_FOUND)
      add_executable(strategy_ontology_dump tests/integration/strategy_ontology_dump.c)
      target_link_libraries(strategy_ontology_dump PRIVATE tb_strategy_ontology)
      if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
        target_compile_options(strategy_ontology_dump PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
      endif()
      add_test(NAME strategy_ontology_python_parity COMMAND "${Python3_EXECUTABLE}"
        "${CMAKE_CURRENT_SOURCE_DIR}/training/strategy_ontology_parity_test.py"
        "$<TARGET_FILE:strategy_ontology_dump>"
        WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
    endif()
  endif()
endif()

# M02.8 causal correlation and Engle-Granger statistics, dev-only.
if(TB_BUILD_SHADOW)
  add_library(tb_causal_statistics STATIC src/strategy/causal_statistics.c)
  target_include_directories(tb_causal_statistics PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
  target_link_libraries(tb_causal_statistics PUBLIC m)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_causal_statistics PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_causal_statistics tests/unit/causal_statistics_test.c)
    target_link_libraries(test_causal_statistics PRIVATE tb_causal_statistics)
    target_compile_options(test_causal_statistics PRIVATE -UNDEBUG)
    add_test(NAME causal_statistics_contracts COMMAND test_causal_statistics)
    find_package(Python3 QUIET COMPONENTS Interpreter)
    if(Python3_Interpreter_FOUND)
      add_executable(causal_statistics_dump tests/integration/causal_statistics_dump.c)
      target_link_libraries(causal_statistics_dump PRIVATE tb_causal_statistics)
      if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
        target_compile_options(causal_statistics_dump PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
      endif()
      add_test(NAME causal_statistics_python_parity COMMAND "${Python3_EXECUTABLE}"
        "${CMAKE_CURRENT_SOURCE_DIR}/training/causal_statistics_parity_test.py"
        "$<TARGET_FILE:causal_statistics_dump>"
        WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
    endif()
  endif()
endif()

# M02.9 causal volatility normalization and structural proximity, dev-only.
if(TB_BUILD_SHADOW)
  add_library(tb_volatility_normalization STATIC src/strategy/volatility_normalization.c)
  target_include_directories(tb_volatility_normalization PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
  target_link_libraries(tb_volatility_normalization PUBLIC m)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_volatility_normalization PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_volatility_normalization tests/unit/volatility_normalization_test.c)
    target_link_libraries(test_volatility_normalization PRIVATE tb_volatility_normalization)
    target_compile_options(test_volatility_normalization PRIVATE -UNDEBUG)
    add_test(NAME volatility_normalization_contracts COMMAND test_volatility_normalization)
    find_package(Python3 QUIET COMPONENTS Interpreter)
    if(Python3_Interpreter_FOUND)
      add_executable(volatility_normalization_dump tests/integration/volatility_normalization_dump.c)
      target_link_libraries(volatility_normalization_dump PRIVATE tb_volatility_normalization)
      if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
        target_compile_options(volatility_normalization_dump PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
      endif()
      add_test(NAME volatility_normalization_python_parity COMMAND "${Python3_EXECUTABLE}"
        "${CMAKE_CURRENT_SOURCE_DIR}/training/volatility_normalization_parity_test.py"
        "$<TARGET_FILE:volatility_normalization_dump>"
        WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
    endif()
  endif()
endif()

# M02.10 causal cross-instrument ratios, divergence and contradiction, dev-only.
if(TB_BUILD_SHADOW)
  add_library(tb_cross_instrument STATIC src/strategy/cross_instrument.c)
  target_include_directories(tb_cross_instrument PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
  target_link_libraries(tb_cross_instrument PUBLIC tb_volatility_normalization tb_causal_statistics m)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_cross_instrument PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_cross_instrument tests/unit/cross_instrument_test.c)
    target_link_libraries(test_cross_instrument PRIVATE tb_cross_instrument)
    target_compile_options(test_cross_instrument PRIVATE -UNDEBUG)
    add_test(NAME cross_instrument_contracts COMMAND test_cross_instrument)
    find_package(Python3 QUIET COMPONENTS Interpreter)
    if(Python3_Interpreter_FOUND)
      add_executable(cross_instrument_dump tests/integration/cross_instrument_dump.c)
      target_link_libraries(cross_instrument_dump PRIVATE tb_cross_instrument)
      if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
        target_compile_options(cross_instrument_dump PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
      endif()
      add_test(NAME cross_instrument_python_parity COMMAND "${Python3_EXECUTABLE}"
        "${CMAKE_CURRENT_SOURCE_DIR}/training/cross_instrument_parity_test.py"
        "$<TARGET_FILE:cross_instrument_dump>"
        WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
    endif()
  endif()
endif()

# M02.11 strategy proposal validation, cross-timeframe reasoning and ranking, dev-only.
if(TB_BUILD_SHADOW)
  add_library(tb_strategy_proposal STATIC src/strategy/strategy_proposal.c)
  target_include_directories(tb_strategy_proposal PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
  target_link_libraries(tb_strategy_proposal PUBLIC
    tb_strategy_ontology tb_volatility_normalization tb_cross_instrument m)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_strategy_proposal PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_strategy_proposal tests/unit/strategy_proposal_test.c)
    target_link_libraries(test_strategy_proposal PRIVATE
      tb_strategy_proposal tb_strategy_geometry tb_elliott_wave)
    target_compile_options(test_strategy_proposal PRIVATE -UNDEBUG)
    add_test(NAME strategy_proposal_contracts COMMAND test_strategy_proposal)
    find_package(Python3 QUIET COMPONENTS Interpreter)
    if(Python3_Interpreter_FOUND)
      add_executable(strategy_proposal_dump tests/integration/strategy_proposal_dump.c)
      target_link_libraries(strategy_proposal_dump PRIVATE tb_strategy_proposal)
      if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
        target_compile_options(strategy_proposal_dump PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
      endif()
      add_test(NAME strategy_proposal_python_parity COMMAND "${Python3_EXECUTABLE}"
        "${CMAKE_CURRENT_SOURCE_DIR}/training/strategy_proposal_parity_test.py"
        "$<TARGET_FILE:strategy_proposal_dump>"
        WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
    endif()
  endif()
endif()

# M09 native benchmark target (component only on non-target virtual hardware).
if(TB_BUILD_SHADOW)
  add_executable(tb_m09_benchmark tools/m09_benchmark.c)
  target_link_libraries(tb_m09_benchmark PRIVATE
    tb_shadow tb_shadow_service tb_strategy_geometry tb_elliott_wave
    tb_causal_pivot tb_strategy_ontology tb_causal_statistics
    tb_volatility_normalization tb_cross_instrument tb_strategy_proposal m)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_m09_benchmark PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
endif()

# M02.2: native TBRATIO2 codec witnesses checked by the isolated offline reader.
if(TARGET tb_calendar_observation AND BUILD_TESTING)
  find_package(Python3 QUIET COMPONENTS Interpreter)
  if(Python3_Interpreter_FOUND)
    add_executable(test_calendar_ratio_v2_witness_dump
      tests/integration/calendar_ratio_v2_witness_dump.c)
    target_link_libraries(test_calendar_ratio_v2_witness_dump PRIVATE tb_calendar_observation)
    if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
      target_compile_options(test_calendar_ratio_v2_witness_dump PRIVATE
        -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
    endif()
    add_test(NAME calendar_ratio_v2_native_witness COMMAND "${Python3_EXECUTABLE}"
      "${CMAKE_CURRENT_SOURCE_DIR}/training/calendar_ratio_v2_native_test.py"
      "$<TARGET_FILE:test_calendar_ratio_v2_witness_dump>"
      WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
    add_test(NAME calendar_ratio_v2_reader_contracts COMMAND "${Python3_EXECUTABLE}"
      -m unittest -v training.calendar_ratio_v2_test
      WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
    add_executable(test_calendar_session_replay_dump
      tests/integration/calendar_session_replay_dump.c)
    target_link_libraries(test_calendar_session_replay_dump PRIVATE tb_calendar_observation)
    if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
      target_compile_options(test_calendar_session_replay_dump PRIVATE
        -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
    endif()
    add_test(NAME calendar_session_replay_contracts COMMAND "${Python3_EXECUTABLE}"
      "${CMAKE_CURRENT_SOURCE_DIR}/training/calendar_session_replay_test.py"
      "$<TARGET_FILE:test_calendar_session_replay_dump>"
      WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
  endif()
endif()

# DSE.18 causal collapse persistence and cross-timeframe evidence (shadow only).
if(TARGET tb_calendar_observation)
  add_library(tb_dse18_evidence STATIC src/market/dse18_evidence.c)
  target_link_libraries(tb_dse18_evidence PUBLIC tb_calendar_observation)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_dse18_evidence PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_dse18_evidence tests/unit/dse18_evidence_test.c)
    target_link_libraries(test_dse18_evidence PRIVATE tb_dse18_evidence)
    target_compile_options(test_dse18_evidence PRIVATE -UNDEBUG)
    add_test(NAME dse18_causal_evidence COMMAND test_dse18_evidence)
    find_package(Python3 QUIET COMPONENTS Interpreter)
    if(Python3_Interpreter_FOUND)
      add_executable(dse18_evidence_dump tests/integration/dse18_evidence_dump.c)
      target_link_libraries(dse18_evidence_dump PRIVATE tb_dse18_evidence)
      target_compile_options(dse18_evidence_dump PRIVATE -UNDEBUG)
      add_test(NAME dse18_evidence_python_parity COMMAND "${Python3_EXECUTABLE}"
        "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/evidence18_test.py" $<TARGET_FILE:dse18_evidence_dump>)
      add_test(NAME dse18_recovery_contracts COMMAND "${Python3_EXECUTABLE}"
        "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/recover18_test.py")
      execute_process(COMMAND "${Python3_EXECUTABLE}" -c "import numpy" RESULT_VARIABLE TB_DSE18_NUMPY_RESULT OUTPUT_QUIET ERROR_QUIET)
      if(TB_DSE18_NUMPY_RESULT EQUAL 0)
        add_test(NAME dse18_corpus_contracts COMMAND "${Python3_EXECUTABLE}"
          "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/corpus18_test.py")
        add_test(NAME dse18_training_contracts COMMAND "${Python3_EXECUTABLE}"
          "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/train18_test.py")
        add_test(NAME dse18_driver_contracts COMMAND "${Python3_EXECUTABLE}"
          "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/run_train18_test.py")
        add_test(NAME dse18_history_fetch_contracts COMMAND "${Python3_EXECUTABLE}"
          "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/fetch_history_test.py")
        execute_process(COMMAND "${Python3_EXECUTABLE}" -c "import sklearn"
          RESULT_VARIABLE tb_dse18_sklearn OUTPUT_QUIET ERROR_QUIET)
        if(tb_dse18_sklearn EQUAL 0)
          add_test(NAME dse18_risk_contracts COMMAND "${Python3_EXECUTABLE}"
            "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/risk18_test.py" $<TARGET_FILE:ratios18_extract>)
          add_test(NAME dse18_usual_hour_contracts COMMAND "${Python3_EXECUTABLE}"
            "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/usual18_test.py")
          add_test(NAME dse18_input_group_contracts COMMAND "${Python3_EXECUTABLE}"
            "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/inputs18_test.py")
          execute_process(COMMAND "${Python3_EXECUTABLE}" -c "import pandas"
            RESULT_VARIABLE tb_dse18_pandas OUTPUT_QUIET ERROR_QUIET)
          if(tb_dse18_pandas EQUAL 0)
            add_test(NAME dse18_block_a_contracts COMMAND "${Python3_EXECUTABLE}"
              "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/block_a18_test.py")
            add_test(NAME dse18_volume_contracts COMMAND "${Python3_EXECUTABLE}"
              "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/volume18_test.py")
            add_test(NAME dse18_horizon_contracts COMMAND "${Python3_EXECUTABLE}"
              "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/horizons18_test.py")
            add_test(NAME dse18_oracle_contracts COMMAND "${Python3_EXECUTABLE}"
              "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/oracle18_test.py")
            add_test(NAME dse18_trade_rule_contracts COMMAND "${Python3_EXECUTABLE}"
              "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/trade18_test.py")
            add_test(NAME dse18_screen_contracts COMMAND "${Python3_EXECUTABLE}"
              "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/screen18_test.py")
            add_test(NAME dse18_threshold_contracts COMMAND "${Python3_EXECUTABLE}"
              "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/thresholds18_test.py")
            add_test(NAME dse18_high_volatility_contracts COMMAND "${Python3_EXECUTABLE}"
              "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/highvol18_test.py")
            add_test(NAME dse18_trend_scalp_contracts COMMAND "${Python3_EXECUTABLE}"
              "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/combo18_test.py")
            add_test(NAME dse18_regime_target_contracts COMMAND "${Python3_EXECUTABLE}"
              "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/regime18_test.py")
            add_test(NAME dse18_news_contracts COMMAND "${Python3_EXECUTABLE}"
              "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/news18_test.py")
            add_test(NAME dse18_news_volatility_contracts COMMAND "${Python3_EXECUTABLE}"
              "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/newsvol18_test.py")
            add_test(NAME dse18_straddle_contracts COMMAND "${Python3_EXECUTABLE}"
              "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/straddle18_test.py")
            add_test(NAME dse18_tick_fill_contracts COMMAND "${Python3_EXECUTABLE}"
              "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/ticks18_test.py")
            add_test(NAME dse18_tick_fetch_contracts COMMAND "${Python3_EXECUTABLE}"
              "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/fetch_ticks_test.py")
          endif()
        endif()
        execute_process(COMMAND "${Python3_EXECUTABLE}" -c "import sklearn"
          RESULT_VARIABLE tb_dse18_sklearn_rc OUTPUT_QUIET ERROR_QUIET)
        if(tb_dse18_sklearn_rc EQUAL 0)
          set(tb_dse18_sklearn_ok TRUE)
        endif()
        if(TARGET tb_volatility_normalization OR TB_BUILD_SHADOW)
          add_executable(vol18_extract research/dse18/vol18_extract.c)
          target_link_libraries(vol18_extract PRIVATE tb_volatility_normalization)
          target_compile_options(vol18_extract PRIVATE -Wall -Wextra -Wpedantic -Werror)
          if(tb_dse18_sklearn_ok)
            add_test(NAME dse18_shadow_contracts COMMAND "${Python3_EXECUTABLE}"
              "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/shadow18_test.py" $<TARGET_FILE:vol18_extract>)
          endif()
        endif()
        add_test(NAME dse18_fill_contracts COMMAND "${Python3_EXECUTABLE}"
          "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/fill18_test.py")
        add_executable(corpus18_extract research/dse18/corpus18_extract.c)
        target_link_libraries(corpus18_extract PRIVATE tb_dse18_evidence)
        target_compile_options(corpus18_extract PRIVATE -Wall -Wextra -Wpedantic -Werror)
        add_executable(ratios18_extract research/dse18/ratios18_extract.c)
        target_link_libraries(ratios18_extract PRIVATE tb_dse18_evidence)
        target_compile_options(ratios18_extract PRIVATE -Wall -Wextra -Wpedantic -Werror)
        add_test(NAME dse18_real_corpus_contracts COMMAND "${Python3_EXECUTABLE}"
          "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/build_corpus18r_test.py" $<TARGET_FILE:corpus18_extract>)
      else()
        message(STATUS "DSE18 corpus contracts unavailable: Python NumPy missing")
      endif()
    endif()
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

# A169A.12g: independent settlement labels and optional V1 native adapter.
if(TARGET tb_behavior_benchmark)
  add_library(tb_behavior_settlement STATIC src/memory/behavior_settlement.c)
  target_link_libraries(tb_behavior_settlement PUBLIC tb_behavior_benchmark)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_behavior_settlement PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_behavior_settlement tests/unit/behavior_settlement_test.c)
    target_link_libraries(test_behavior_settlement PRIVATE tb_behavior_settlement)
    target_compile_options(test_behavior_settlement PRIVATE -UNDEBUG)
    add_test(NAME behavior_settlement_contracts COMMAND test_behavior_settlement)
  endif()
  if(TB_HYPERROOT_DEV)
    add_library(tb_behavior_hfx STATIC src/memory/behavior_hfx.c)
    target_include_directories(tb_behavior_hfx PUBLIC "${TB_HYPERROOT_DEV}/include")
    target_link_libraries(tb_behavior_hfx PUBLIC tb_behavior_settlement tb_ratio_wire)
    if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
      target_compile_options(tb_behavior_hfx PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
    endif()
  endif()
endif()

if(TARGET tb_behavior_router AND BUILD_TESTING)
  add_executable(test_behavior_router_arbitration tests/unit/behavior_router_arbitration_test.c)
  target_link_libraries(test_behavior_router_arbitration PRIVATE tb_behavior_router)
  target_compile_options(test_behavior_router_arbitration PRIVATE -UNDEBUG)
  add_test(NAME behavior_router_native_arbitration COMMAND test_behavior_router_arbitration)
endif()

# A169A.12h.1: separate calendar expert ABI, shared numerical kernel.
if(TARGET tb_math_experts AND TARGET tb_calendar_observation)
  add_library(tb_calendar_experts STATIC src/nn/calendar_experts.c)
  target_link_libraries(tb_calendar_experts PUBLIC tb_math_experts tb_calendar_observation)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_calendar_experts PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_calendar_experts tests/unit/calendar_experts_test.c)
    target_link_libraries(test_calendar_experts PRIVATE tb_calendar_experts)
    target_compile_options(test_calendar_experts PRIVATE -UNDEBUG)
    add_test(NAME calendar_experts_abi COMMAND test_calendar_experts)
  endif()
endif()

# A169A.12h.2: calendar-aware position consultant.
if(TARGET tb_calendar_experts AND TARGET tb_position_consultant)
  add_library(tb_calendar_position STATIC src/nn/calendar_position.c)
  target_link_libraries(tb_calendar_position PUBLIC tb_calendar_experts tb_position_consultant)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_calendar_position PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_calendar_position tests/unit/calendar_position_test.c)
    target_link_libraries(test_calendar_position PRIVATE tb_calendar_position)
    target_compile_options(test_calendar_position PRIVATE -UNDEBUG)
    add_test(NAME calendar_position_abi COMMAND test_calendar_position)
  endif()
endif()

# A169A.12h.3: four-mode V2 protective router.
if(TARGET tb_calendar_position AND TARGET tb_behavior_router AND TARGET tb_behavior_replay)
  add_library(tb_behavior_calendar_router STATIC src/risk/behavior_calendar_router.c)
  target_link_libraries(tb_behavior_calendar_router PUBLIC tb_calendar_position tb_behavior_router tb_behavior_replay)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_behavior_calendar_router PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_behavior_calendar_router tests/unit/behavior_calendar_router_test.c)
    target_link_libraries(test_behavior_calendar_router PRIVATE tb_behavior_calendar_router)
    target_compile_options(test_behavior_calendar_router PRIVATE -UNDEBUG)
    add_test(NAME behavior_calendar_router_contracts COMMAND test_behavior_calendar_router)
  endif()
endif()

if(TARGET tb_calendar_experts AND BUILD_TESTING)
  find_package(Python3 QUIET COMPONENTS Interpreter)
  if(Python3_Interpreter_FOUND)
    add_executable(test_calendar_experts_parity_dump tests/unit/calendar_experts_parity_dump.c)
    target_link_libraries(test_calendar_experts_parity_dump PRIVATE tb_calendar_experts)
    add_test(NAME calendar_experts_python_parity COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/training/calendar_experts_parity_test.py" "$<TARGET_FILE:test_calendar_experts_parity_dump>")
  endif()
endif()

# A169A.12h.5: causal, deterministic historical analogue benchmark producer.
if(TARGET tb_behavior_benchmark AND TARGET tb_calendar_observation)
  add_library(tb_behavior_forecast STATIC src/risk/behavior_forecast.c)
  target_link_libraries(tb_behavior_forecast PUBLIC tb_behavior_benchmark tb_calendar_observation)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_behavior_forecast PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_behavior_forecast tests/unit/behavior_forecast_test.c)
    target_link_libraries(test_behavior_forecast PRIVATE tb_behavior_forecast)
    target_compile_options(test_behavior_forecast PRIVATE -UNDEBUG)
    add_test(NAME behavior_forecast_analogues COMMAND test_behavior_forecast)
  endif()
endif()

# A169A.12h.6: bar-driven shadow lifecycle, real native observer integration fixture.
if(TARGET tb_behavior_calendar_router AND TARGET tb_behavior_forecast AND TARGET tb_behavior_settlement)
  add_library(tb_behavior_lifecycle STATIC src/risk/behavior_lifecycle.c)
  target_link_libraries(tb_behavior_lifecycle PUBLIC tb_behavior_calendar_router tb_behavior_forecast tb_behavior_settlement)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_behavior_lifecycle PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_behavior_lifecycle tests/integration/behavior_lifecycle_test.c)
    target_link_libraries(test_behavior_lifecycle PRIVATE tb_behavior_lifecycle)
    target_compile_options(test_behavior_lifecycle PRIVATE -UNDEBUG)
    add_test(NAME behavior_native_lifecycle COMMAND test_behavior_lifecycle)
  endif()
endif()

# A169A.12h.7a: independent executable quote replay reference kernel.
if(TB_BUILD_SHADOW)
  add_library(tb_behavior_quote_replay STATIC src/risk/behavior_quote_replay.c)
  target_link_libraries(tb_behavior_quote_replay PUBLIC trading_bot_core)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_behavior_quote_replay PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_behavior_quote_replay tests/unit/behavior_quote_replay_test.c)
    target_link_libraries(test_behavior_quote_replay PRIVATE tb_behavior_quote_replay)
    target_compile_options(test_behavior_quote_replay PRIVATE -UNDEBUG)
    add_test(NAME behavior_quote_replay_contracts COMMAND test_behavior_quote_replay)
  endif()
endif()

# A169A.12h.7b: native lifecycle adapter for common executable quote path.
if(TARGET tb_behavior_lifecycle AND TARGET tb_behavior_quote_replay)
  add_library(tb_behavior_paired_replay STATIC src/risk/behavior_paired_replay.c)
  target_link_libraries(tb_behavior_paired_replay PUBLIC tb_behavior_lifecycle tb_behavior_quote_replay)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_behavior_paired_replay PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
endif()

if(TARGET tb_behavior_paired_replay AND BUILD_TESTING)
  add_executable(test_behavior_paired_replay tests/integration/behavior_paired_replay_test.c)
  target_link_libraries(test_behavior_paired_replay PRIVATE tb_behavior_paired_replay)
  target_compile_options(test_behavior_paired_replay PRIVATE -UNDEBUG)
  add_test(NAME behavior_paired_quote_lifecycle COMMAND test_behavior_paired_replay)
endif()

# A169A.12h.8e.1: native historical quote reader and causal M1 construction.
if(TB_BUILD_SHADOW)
  add_library(tb_quote_stream STATIC src/market/quote_stream.c)
  target_link_libraries(tb_quote_stream PUBLIC trading_bot_core)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_quote_stream PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(TARGET tb_shadow_service)
    target_link_libraries(tb_shadow_service PUBLIC tb_quote_stream)
  endif()
  if(BUILD_TESTING)
    add_executable(test_quote_stream tests/unit/quote_stream_test.c)
    target_link_libraries(test_quote_stream PRIVATE tb_quote_stream)
    target_compile_options(test_quote_stream PRIVATE -UNDEBUG)
    add_test(NAME quote_stream_contracts COMMAND test_quote_stream)
  endif()
endif()

if(TARGET tb_quote_stream AND BUILD_TESTING)
  find_package(Python3 QUIET COMPONENTS Interpreter)
  if(Python3_Interpreter_FOUND)
    add_executable(test_quote_stream_parity_dump tests/unit/quote_stream_parity_dump.c)
    target_link_libraries(test_quote_stream_parity_dump PRIVATE tb_quote_stream)
    add_test(NAME quote_stream_python_parity COMMAND ${Python3_EXECUTABLE}
      ${CMAKE_CURRENT_SOURCE_DIR}/training/quote_stream_parity_test.py $<TARGET_FILE:test_quote_stream_parity_dump>)
  endif()
endif()


# A169A.12h.8e.3: single-session native binary stream to paired replay.
if(TARGET tb_quote_stream AND TARGET tb_behavior_paired_replay)
  add_library(tb_behavior_stream_replay STATIC src/risk/behavior_stream_replay.c)
  target_link_libraries(tb_behavior_stream_replay PUBLIC tb_quote_stream tb_behavior_paired_replay OpenSSL::Crypto)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_behavior_stream_replay PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_behavior_stream_replay tests/integration/behavior_stream_replay_test.c)
    target_link_libraries(test_behavior_stream_replay PRIVATE tb_behavior_stream_replay)
    target_compile_options(test_behavior_stream_replay PRIVATE -UNDEBUG)
    add_test(NAME behavior_native_stream_replay COMMAND test_behavior_stream_replay)
  endif()
endif()

if(TARGET tb_behavior_quote_replay AND BUILD_TESTING)
  add_executable(test_quote_entry_anchor tests/unit/quote_entry_anchor_test.c)
  target_link_libraries(test_quote_entry_anchor PRIVATE tb_behavior_quote_replay)
  target_compile_options(test_quote_entry_anchor PRIVATE -UNDEBUG)
  add_test(NAME quote_entry_anchor_contracts COMMAND test_quote_entry_anchor)
endif()
if(TARGET tb_behavior_stream_replay AND BUILD_TESTING AND Python3_Interpreter_FOUND)
  add_test(NAME native_replay_segment_contracts COMMAND "${Python3_EXECUTABLE}"
    "${CMAKE_CURRENT_SOURCE_DIR}/training/native_replay_segment_test.py")
endif()

if(TARGET tb_quote_stream AND BUILD_TESTING AND Python3_Interpreter_FOUND)
  add_test(NAME provider_corpus_contracts COMMAND "${Python3_EXECUTABLE}"
    "${CMAKE_CURRENT_SOURCE_DIR}/training/provider_corpus_test.py")
endif()

# A169A.12h.8e.6: exact quote-derived calendar ratio packet parity.
if(TARGET tb_quote_stream AND TARGET tb_calendar_observation AND BUILD_TESTING AND Python3_Interpreter_FOUND)
  add_executable(test_quote_ratio_parity_dump tests/integration/quote_ratio_parity_dump.c)
  target_link_libraries(test_quote_ratio_parity_dump PRIVATE tb_quote_stream tb_calendar_observation)
  add_test(NAME quote_calendar_ratio_python_parity COMMAND "${Python3_EXECUTABLE}"
    "${CMAKE_CURRENT_SOURCE_DIR}/training/quote_ratio_parity_test.py" $<TARGET_FILE:test_quote_ratio_parity_dump>)
endif()

# A169A.12h.8e.7: offline multi-source economics contracts.
if(BUILD_TESTING AND Python3_Interpreter_FOUND)
  add_test(NAME multi_provider_economic_contracts COMMAND "${Python3_EXECUTABLE}"
    "${CMAKE_CURRENT_SOURCE_DIR}/training/multi_provider_economics_test.py")
endif()

# A169A.12h.8e.7a: independent market-maker training campaign.
if(BUILD_TESTING AND Python3_Interpreter_FOUND)
  add_test(NAME venue_training_contracts COMMAND "${Python3_EXECUTABLE}"
    "${CMAKE_CURRENT_SOURCE_DIR}/training/venue_training_test.py")
endif()

# A169A.12h.8e.7b: strict bid/ask H1 acquisition sample contracts.
if(BUILD_TESTING AND Python3_Interpreter_FOUND)
  add_test(NAME paired_h1_contracts COMMAND "${Python3_EXECUTABLE}"
    "${CMAKE_CURRENT_SOURCE_DIR}/training/paired_h1_test.py")
  add_test(NAME paired_h1_campaign_contracts COMMAND "${Python3_EXECUTABLE}"
    "${CMAKE_CURRENT_SOURCE_DIR}/training/paired_h1_campaign_test.py")
  add_test(NAME h1_side_join_contracts COMMAND "${Python3_EXECUTABLE}"
    "${CMAKE_CURRENT_SOURCE_DIR}/training/h1_side_join_test.py")
  add_test(NAME archive_receipt_review_contracts COMMAND "${Python3_EXECUTABLE}"
    "${CMAKE_CURRENT_SOURCE_DIR}/training/archive_receipt_review_test.py")
  add_test(NAME provider_corpus_offline_contracts COMMAND "${Python3_EXECUTABLE}"
    "${CMAKE_CURRENT_SOURCE_DIR}/training/provider_corpus_offline_test.py")
  add_test(NAME provider_archive_inventory_contracts COMMAND "${Python3_EXECUTABLE}"
    "${CMAKE_CURRENT_SOURCE_DIR}/training/provider_archive_inventory_test.py")
  add_test(NAME provider_readiness_contracts COMMAND "${Python3_EXECUTABLE}"
    "${CMAKE_CURRENT_SOURCE_DIR}/training/provider_readiness_test.py")
endif()

# A169A.12h.8e.7g: bounded archive acquisition remediation.
if(BUILD_TESTING)
  find_package(Python3 QUIET COMPONENTS Interpreter)
  if(Python3_Interpreter_FOUND)
    add_test(NAME provider_acquisition_remediation_contracts COMMAND "${Python3_EXECUTABLE}"
      "${CMAKE_CURRENT_SOURCE_DIR}/training/test_provider_acquisition_remediation.py")
  endif()
endif()

# A169A.12h.8e.7h–7m: offline corpus qualification. No downloads or NN training.
if(BUILD_TESTING)
  find_package(Python3 QUIET COMPONENTS Interpreter)
  add_executable(test_real_h1_parity_dump tests/integration/real_h1_parity_dump.c)
  target_compile_features(test_real_h1_parity_dump PRIVATE c_std_11)
  if(UNIX)
    target_link_libraries(test_real_h1_parity_dump PRIVATE m)
  endif()
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(test_real_h1_parity_dump PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(Python3_Interpreter_FOUND)
    add_test(NAME independent_native_h1_parity COMMAND "${Python3_EXECUTABLE}"
      "${CMAKE_CURRENT_SOURCE_DIR}/training/provider_h1_parity_test.py" $<TARGET_FILE:test_real_h1_parity_dump>)
  endif()
  if(TARGET tb_quote_stream)
    add_executable(test_real_quote_parity_dump tests/integration/real_quote_parity_dump.c)
    target_link_libraries(test_real_quote_parity_dump PRIVATE tb_quote_stream)
    if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
      target_compile_options(test_real_quote_parity_dump PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
    endif()
  endif()
  if(TARGET tb_quote_stream AND TARGET tb_calendar_observation)
    add_executable(test_dynamic_ratio_dump tests/integration/dynamic_ratio_dump.c)
    target_link_libraries(test_dynamic_ratio_dump PRIVATE tb_quote_stream tb_calendar_observation)
    if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
      target_compile_options(test_dynamic_ratio_dump PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
    endif()
    if(Python3_Interpreter_FOUND)
      add_test(NAME offline_corpus_qualification_contracts COMMAND "${Python3_EXECUTABLE}"
        "${CMAKE_CURRENT_SOURCE_DIR}/training/offline_qualification_test.py"
        $<TARGET_FILE:test_real_quote_parity_dump> $<TARGET_FILE:test_real_h1_parity_dump> $<TARGET_FILE:test_dynamic_ratio_dump>)
      set_tests_properties(offline_corpus_qualification_contracts PROPERTIES TIMEOUT 900)
    endif()
  endif()
endif()

if(TARGET test_dynamic_ratio_dump AND BUILD_TESTING AND Python3_Interpreter_FOUND)
  add_test(NAME dynamic_native_ratio_component COMMAND "${Python3_EXECUTABLE}"
    "${CMAKE_CURRENT_SOURCE_DIR}/training/dynamic_ratio_component_test.py" $<TARGET_FILE:test_dynamic_ratio_dump>)
endif()

# A169A.12h.8e.7n: native replay receipt assembly (offline synthetic fixtures).
if(BUILD_TESTING AND Python3_Interpreter_FOUND)
  add_test(NAME native_receipt_assembly_contracts COMMAND "${Python3_EXECUTABLE}"
    "${CMAKE_CURRENT_SOURCE_DIR}/training/native_receipt_assembly_test.py")
endif()

# 7o–7p: training-only synthetic contracts, no model fitting.
option(TB_TEST_TRAINING_PYTORCH "Run offline NumPy/PyTorch training component tests" OFF)
if(BUILD_TESTING AND Python3_Interpreter_FOUND AND TB_TEST_TRAINING_PYTORCH)
  add_test(NAME calendar_expert_training_contracts COMMAND "${Python3_EXECUTABLE}"
    "${CMAKE_CURRENT_SOURCE_DIR}/training/calendar_expert_training_test.py")
endif()

# 7q.6q: synthetic reconstructed-state diagnostic with real native binaries.
if(TARGET test_dynamic_ratio_dump AND TARGET test_real_quote_parity_dump AND TARGET test_real_h1_parity_dump AND BUILD_TESTING AND Python3_Interpreter_FOUND)
  add_test(NAME ctrader_native_diagnostic_contracts COMMAND "${Python3_EXECUTABLE}"
    "${CMAKE_CURRENT_SOURCE_DIR}/training/ctrader_native_diagnostic_test.py"
    $<TARGET_FILE:test_real_quote_parity_dump> $<TARGET_FILE:test_real_h1_parity_dump> $<TARGET_FILE:test_dynamic_ratio_dump>)
  set_tests_properties(ctrader_native_diagnostic_contracts PROPERTIES TIMEOUT 900)
endif()

# 7q.6t: actual C-generated V2 receipt/segment -> Python execution review.
if(BUILD_TESTING AND Python3_Interpreter_FOUND AND TARGET test_behavior_stream_replay)
  add_test(NAME native_v2_multifill_review_contracts COMMAND "${Python3_EXECUTABLE}"
    "${CMAKE_CURRENT_SOURCE_DIR}/training/multifill_replay_review_test.py" --native-exe $<TARGET_FILE:test_behavior_stream_replay>)
  set_tests_properties(native_v2_multifill_review_contracts PROPERTIES TIMEOUT 180)
endif()


# 7q.7c: independently authorized diagnostic retention.
if(BUILD_TESTING AND Python3_Interpreter_FOUND)
  add_test(NAME retention_pin_authority_contracts COMMAND "${Python3_EXECUTABLE}"
    "${CMAKE_CURRENT_SOURCE_DIR}/training/retention_pin_authority_test.py")
  if(TARGET test_behavior_stream_replay)
    add_test(NAME retained_native_multifill_authority_contracts COMMAND "${Python3_EXECUTABLE}"
      "${CMAKE_CURRENT_SOURCE_DIR}/training/retained_multifill_replay_test.py"
      --native-exe $<TARGET_FILE:test_behavior_stream_replay>)
    set_tests_properties(retained_native_multifill_authority_contracts PROPERTIES TIMEOUT 180)
  endif()
endif()

if(BUILD_TESTING AND Python3_Interpreter_FOUND AND CMAKE_SYSTEM_NAME STREQUAL "Linux")
  add_test(NAME retention_authority_ipc_contracts COMMAND "${Python3_EXECUTABLE}"
    "${CMAKE_CURRENT_SOURCE_DIR}/training/retention_authority_ipc_test.py")
  set_tests_properties(retention_authority_ipc_contracts PROPERTIES TIMEOUT 30)
endif()

# 7q.7d: privileged qualification is explicit; never silently skip as a pass.
option(TB_TEST_PRIVILEGED_AUTHORITY "Enable disposable root-only authority isolation tests" OFF)
if(TB_TEST_PRIVILEGED_AUTHORITY)
  if(NOT BUILD_TESTING OR NOT CMAKE_SYSTEM_NAME STREQUAL "Linux")
    message(FATAL_ERROR "Privileged authority qualification requires Linux and BUILD_TESTING")
  endif()
  find_package(Python3 REQUIRED COMPONENTS Interpreter)
  add_test(NAME retention_monotonic_store_contracts COMMAND "${Python3_EXECUTABLE}" -B
    "${CMAKE_CURRENT_SOURCE_DIR}/training/retention_monotonic_store_test.py")
  set_tests_properties(retention_monotonic_store_contracts PROPERTIES TIMEOUT 120)
endif()

# 7q.7f: simulated exact-record monotonic anchor; never a hardware qualification.
if(BUILD_TESTING AND Python3_Interpreter_FOUND)
  add_test(NAME retention_anchor_contracts COMMAND "${Python3_EXECUTABLE}" -B
    "${CMAKE_CURRENT_SOURCE_DIR}/training/test_retention_anchor.py")
  set_tests_properties(retention_anchor_contracts PROPERTIES TIMEOUT 30)
endif()

# NN decision stage 1: calendar-aware entry consultant, shadow only.
if(TARGET tb_calendar_experts AND TARGET tb_consultant)
  add_library(tb_calendar_consultant STATIC src/nn/calendar_consultant.c)
  target_link_libraries(tb_calendar_consultant PUBLIC tb_calendar_experts tb_consultant)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_calendar_consultant PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  if(BUILD_TESTING)
    add_executable(test_calendar_consultant tests/unit/calendar_consultant_test.c)
    target_link_libraries(test_calendar_consultant PRIVATE tb_calendar_consultant)
    target_compile_options(test_calendar_consultant PRIVATE -UNDEBUG)
    add_test(NAME calendar_entry_consultant_contracts COMMAND test_calendar_consultant)
  endif()
endif()
if(BUILD_TESTING AND Python3_Interpreter_FOUND AND TB_TEST_TRAINING_PYTORCH)
  add_test(NAME calendar_decision_training_contracts COMMAND "${Python3_EXECUTABLE}" -B
    "${CMAKE_CURRENT_SOURCE_DIR}/training/test_fit_calendar_decision.py")
endif()

if(BUILD_TESTING AND Python3_Interpreter_FOUND AND TB_TEST_TRAINING_PYTORCH)
  add_test(NAME calendar_economics_training_contracts COMMAND "${Python3_EXECUTABLE}" -B
    "${CMAKE_CURRENT_SOURCE_DIR}/training/test_fit_calendar_economics.py")
endif()

# NN.2: local prepared expert-to-consultant features and supervision contracts.
if(BUILD_TESTING AND Python3_Interpreter_FOUND AND TB_TEST_TRAINING_PYTORCH)
  add_test(NAME calendar_decision_feature_contracts COMMAND "${Python3_EXECUTABLE}" -B
    "${CMAKE_CURRENT_SOURCE_DIR}/training/test_calendar_decision_features.py")
  add_test(NAME calendar_decision_fold_contracts COMMAND "${Python3_EXECUTABLE}" -B
    "${CMAKE_CURRENT_SOURCE_DIR}/training/test_calendar_decision_fold.py")
endif()

# NN.3I: isolated native research evidence, no production linkage.
if(BUILD_TESTING)
  add_executable(test_nn3i_evidence tests/unit/nn3i_evidence_test.c)
  target_include_directories(test_nn3i_evidence PRIVATE training/native)
  target_link_libraries(test_nn3i_evidence PRIVATE m)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(test_nn3i_evidence PRIVATE -UNDEBUG -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
  endif()
  add_test(NAME nn3i_research_evidence COMMAND test_nn3i_evidence)
endif()

# Paper trading bot: public data in, simulated orders only, no order authority.
if(UNIX AND TARGET tb_calendar_observation)
  add_library(tb_paper STATIC src/paper/paper_core.c src/paper/paper_engine.c)
  target_link_libraries(tb_paper PUBLIC tb_calendar_observation m)
  target_include_directories(tb_paper PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/src/paper)
  add_executable(paper_bot src/paper/paper_bot.c)
  target_link_libraries(paper_bot PRIVATE tb_paper)
  if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(tb_paper PRIVATE -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
    target_compile_options(paper_bot PRIVATE -Wall -Wextra -Wpedantic -Werror)
  endif()
  if(BUILD_TESTING)
    add_executable(test_paper tests/unit/paper_test.c)
    target_link_libraries(test_paper PRIVATE tb_paper)
    target_compile_options(test_paper PRIVATE -UNDEBUG)
    add_test(NAME paper_bot_contracts COMMAND test_paper ${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/paper_volatility_v1.txt)
    find_package(Python3 COMPONENTS Interpreter)
    if(Python3_Interpreter_FOUND)
      add_test(NAME paper_bot_live_loop COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/paper_live_test.py"
               $<TARGET_FILE:paper_bot> "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/paper_volatility_v1.txt")
      execute_process(COMMAND "${Python3_EXECUTABLE}" -c "import numpy, pandas, sklearn"
                      RESULT_VARIABLE TB_NO_RESEARCH_PYTHON OUTPUT_QUIET ERROR_QUIET)
      if(NOT TB_NO_RESEARCH_PYTHON AND TARGET ratios18_extract AND TARGET vol18_extract)
        add_test(NAME paper_bot_parity COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/research/dse18/export_paper18_test.py"
                 $<TARGET_FILE:paper_bot> $<TARGET_FILE:ratios18_extract> $<TARGET_FILE:vol18_extract>)
      endif()
    endif()
  endif()
endif()
