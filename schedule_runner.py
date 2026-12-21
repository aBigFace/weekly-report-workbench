"""Entry point invoked by the local operating system scheduler."""
from report_workbench.core.daily_schedule import tick

if __name__ == "__main__":
    tick()
