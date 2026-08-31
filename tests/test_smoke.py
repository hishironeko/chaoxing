def test_core_modules_importable():
    import main
    import app
    from api import base

    assert callable(main.process_course)
    assert app.app is not None
    assert hasattr(base, "Chaoxing")
