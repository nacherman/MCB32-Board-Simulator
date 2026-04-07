# build/__init__.py
# Package entry point — exposes the two main public symbols.
# Import ToolchainManager/load_external_libs from toolchain, BuildSystem from build_system.
from .toolchain import ToolchainManager, load_external_libs
from .build_system import BuildSystem
