import sys
print("Python version:", sys.version)
print("sys.path:", sys.path)

try:
    import structlog
    print("structlog imported successfully!")
    print("structlog version:", structlog.__version__)
    print("structlog path:", structlog.__file__)
    print("structlog modules:", dir(structlog))
except Exception as e:
    print("Error importing structlog:", e)
    import traceback
    traceback.print_exc()
