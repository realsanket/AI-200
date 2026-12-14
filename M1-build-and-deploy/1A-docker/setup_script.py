"""A setup script the Dockerfile runs while the image is built (RUN), not when a container starts.

It checks that the packages installed and prints what this build uses. If it fails, the build fails.
"""
import sys
from importlib.metadata import version

print(f"setup_script: Python {sys.version.split()[0]}, Flask {version('flask')}, gunicorn {version('gunicorn')}")
