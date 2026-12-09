"""旧包名 ``Kook`` 兼容垫片。

包目录已更名为 ``KookAdapter``；本包将旧导入路径别名到新包，
并将在下个大版本移除。请迁移到 ``from KookAdapter import KookAdapter``。
"""

import sys
import warnings

from KookAdapter import KookAdapter, __version__
from KookAdapter import CallApi, Converter, Core

warnings.warn(
    "包名 Kook 已更名为 KookAdapter，旧导入路径将在下个大版本移除；"
    "请改用 `from KookAdapter import KookAdapter`。",
    DeprecationWarning,
    stacklevel=2,
)

sys.modules[__name__ + ".CallApi"] = CallApi
sys.modules[__name__ + ".Converter"] = Converter
sys.modules[__name__ + ".Core"] = Core

__all__ = ["KookAdapter", "__version__"]