"""包名统一：新包 KookAdapter 可导入，旧包名 Kook 垫片兼容且指向同一对象。"""

import sys

import pytest


def test_new_package_importable():
    import KookAdapter as pkg
    from KookAdapter import KookAdapter

    assert KookAdapter.__name__ == "KookAdapter"
    assert pkg.__version__
    assert "KookAdapter" in pkg.__all__


def test_old_package_shim_reexport_identity():
    sys.modules.pop("Kook", None)
    with pytest.warns(DeprecationWarning, match="KookAdapter"):
        import Kook as old_pkg
    from KookAdapter import KookAdapter as NewCls

    assert old_pkg.KookAdapter is NewCls
    from Kook import KookAdapter as ShimCls

    assert ShimCls is NewCls


def test_old_submodule_paths_alias_new_modules():
    sys.modules.pop("Kook", None)
    with pytest.warns(DeprecationWarning):
        import Kook  # noqa: F401
    import Kook.Converter
    import Kook.Core
    import KookAdapter.Converter
    import KookAdapter.Core

    assert Kook.Core is KookAdapter.Core
    assert Kook.Converter is KookAdapter.Converter

    from Kook.Converter import KookAdapterConverter as OldConv
    from KookAdapter.Converter import KookAdapterConverter as NewConv

    assert OldConv is NewConv