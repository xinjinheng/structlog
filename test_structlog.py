import sys
import os

# Add the src directory to the Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

try:
    import structlog
    print("structlog imported successfully!")
    print("structlog version:", structlog.__version__)
    print("structlog path:", structlog.__file__)
    print("structlog modules:", [m for m in dir(structlog) if not m.startswith('_')])
    print("structlog.causal imported:", hasattr(structlog, 'causal'))
    print("structlog.nlp imported:", hasattr(structlog, 'nlp'))
    print("structlog.multimodal imported:", hasattr(structlog, 'multimodal'))
    print("structlog.anomaly imported:", hasattr(structlog, 'anomaly'))
    print("structlog.consistency imported:", hasattr(structlog, 'consistency'))
except Exception as e:
    print("Error importing structlog:", e)
    import traceback
    traceback.print_exc()
