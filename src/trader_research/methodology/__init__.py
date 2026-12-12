"""Expose deterministic computational-methodology engineering services.

The package validates method contracts and supplied implementations, runs
diagnostics and multiple-testing controls, and packages admitted evidence. It
does not author code, execute trading experiments, or place code on a live path.
"""

from .bar_signal import (
    BAR_VALIDATOR as BAR_CASE_VALIDATOR, BarExample, BarRule,
    compact_brief as compact_bar_brief, validator_digest as bar_validator_digest,
)
from .contracts import MethodContract, MethodRegistryEntry, MethodValidationReport, ParameterSpec
from .components import MATERIAL_FIELDS, ComponentDefinition, component_formal_blockers
from .component_schema import component_definition_schema
from .component_services import ComponentServices
from .numerical_conformance import VALIDATOR as NAMED_CASE_VALIDATOR
from .numerical_reference import case_validator_digests
from .numerical_review import (
    OPERATION as NUMERICAL_SIGNAL_OPERATION,
    NumericalReview,
    ReviewValue,
    review_validator_digest,
)
from .packaging import MethodPackageManifest, method_package_path, package_method_artifact
from .registry import get_method, list_methods, maintained_method_contracts
from .services import (
    MATH_COMPILE_KERNEL,
    MATH_GENERATE_CPP_KERNEL,
    MATH_LIST_METHOD_CONTRACTS,
    MATH_PACKAGE_METHOD_ARTIFACT,
    MATH_REGISTER_METHOD_IMPLEMENTATION,
    MATH_RUN_INDICATOR_FIXTURES,
    MATH_RUN_MULTIPLE_TESTING_REPORT,
    MATH_RUN_SIGNAL_DIAGNOSTICS,
    MATH_RUN_SIGNAL_FIXTURES,
    MATH_VALIDATE_METHOD_CONTRACT,
    math_compile_kernel,
    math_generate_cpp_kernel,
    math_list_method_contracts,
    math_package_method_artifact,
    math_register_method_implementation,
    math_run_indicator_fixtures,
    math_run_multiple_testing_report,
    math_run_signal_diagnostics,
    math_run_signal_fixtures,
    math_validate_method_contract,
)


__all__ = [
    "BAR_CASE_VALIDATOR",
    "BarExample",
    "BarRule",
    "bar_validator_digest",
    "compact_bar_brief",
    "MATERIAL_FIELDS",
    "NAMED_CASE_VALIDATOR",
    "NUMERICAL_SIGNAL_OPERATION",
    "NumericalReview",
    "ReviewValue",
    "case_validator_digests",
    "review_validator_digest",
    "ComponentDefinition",
    "ComponentServices",
    "component_formal_blockers",
    "component_definition_schema",
    "MATH_COMPILE_KERNEL",
    "MATH_GENERATE_CPP_KERNEL",
    "MATH_LIST_METHOD_CONTRACTS",
    "MATH_PACKAGE_METHOD_ARTIFACT",
    "MATH_REGISTER_METHOD_IMPLEMENTATION",
    "MATH_RUN_INDICATOR_FIXTURES",
    "MATH_RUN_MULTIPLE_TESTING_REPORT",
    "MATH_RUN_SIGNAL_DIAGNOSTICS",
    "MATH_RUN_SIGNAL_FIXTURES",
    "MATH_VALIDATE_METHOD_CONTRACT",
    "MethodContract",
    "MethodPackageManifest",
    "MethodRegistryEntry",
    "MethodValidationReport",
    "ParameterSpec",
    "get_method",
    "list_methods",
    "maintained_method_contracts",
    "math_compile_kernel",
    "math_generate_cpp_kernel",
    "math_list_method_contracts",
    "math_package_method_artifact",
    "math_register_method_implementation",
    "math_run_indicator_fixtures",
    "math_run_multiple_testing_report",
    "math_run_signal_diagnostics",
    "math_run_signal_fixtures",
    "math_validate_method_contract",
    "method_package_path",
    "package_method_artifact",
]
