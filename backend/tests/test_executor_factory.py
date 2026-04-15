def test_future_executor_factory_supports_new_instance():
    from executor.future_executor import get_executor

    a = get_executor()
    b = get_executor()
    assert a is b

    x = get_executor(new_instance=True)
    y = get_executor(new_instance=True)
    assert x is not a
    assert y is not a
    assert x is not y

