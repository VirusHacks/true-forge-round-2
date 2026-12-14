import domains
import harness


def test_packages_import():
    assert harness.__doc__ and domains.__doc__
