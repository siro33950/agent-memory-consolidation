PLIST_PREFIX = com.amc
PLIST_DIR    = $(HOME)/Library/LaunchAgents
BIN          = $(CURDIR)/.venv/bin
LOGS         = $(CURDIR)/data/logs

LABELS = consolidate structure distill generate-norms generate

define GENERATE_PLISTS_PY
import plistlib, pathlib

plist_dir = pathlib.Path("$(PLIST_DIR)")
plist_dir.mkdir(parents=True, exist_ok=True)

jobs = [
    ("com.amc.consolidate", "amc-consolidate", "consolidate.log", {"Hour": 3, "Minute": 0}),
    ("com.amc.structure", "amc-structure", "structure.log", {"Weekday": 1, "Hour": 3, "Minute": 30}),
    ("com.amc.distill", "amc-distill", "distill.log", {"Weekday": 1, "Hour": 4, "Minute": 0}),
    ("com.amc.generate-norms", "amc-generate-norms", "generate-norms.log", {"Day": 1, "Hour": 4, "Minute": 30}),
    ("com.amc.generate", "amc-generate", "generate.log", {"Day": 1, "Hour": 5, "Minute": 0}),
]

for label, cmd, log, schedule in jobs:
    plist = {
        "Label": label,
        "ProgramArguments": ["$(BIN)/" + cmd],
        "WorkingDirectory": "$(CURDIR)",
        "StartCalendarInterval": schedule,
        "StandardOutPath": "$(LOGS)/" + log,
        "StandardErrorPath": "$(LOGS)/" + log,
    }
    path = plist_dir / (label + ".plist")
    with path.open("wb") as f:
        plistlib.dump(plist, f)
    print("  Generated " + label + ".plist")
endef
export GENERATE_PLISTS_PY

.PHONY: schedule-install schedule-uninstall schedule-status schedule-logs

schedule-install:
	@mkdir -p $(LOGS)
	@uv pip install -q -e $(CURDIR)
	@printenv GENERATE_PLISTS_PY | $(BIN)/python -
	@for label in $(LABELS); do \
		launchctl bootout gui/$$(id -u) $(PLIST_DIR)/$(PLIST_PREFIX).$$label.plist 2>/dev/null || true; \
		launchctl bootstrap gui/$$(id -u) $(PLIST_DIR)/$(PLIST_PREFIX).$$label.plist && \
		echo "  Registered $(PLIST_PREFIX).$$label"; \
	done

schedule-uninstall:
	@for label in $(LABELS); do \
		launchctl bootout gui/$$(id -u) $(PLIST_DIR)/$(PLIST_PREFIX).$$label.plist 2>/dev/null && \
		echo "  Unregistered $(PLIST_PREFIX).$$label" || true; \
		rm -f $(PLIST_DIR)/$(PLIST_PREFIX).$$label.plist; \
	done

schedule-status:
	@launchctl list | grep $(PLIST_PREFIX) || echo "No scheduled jobs found"

schedule-logs:
	@for log in $(LABELS); do \
		if [ -f "$(LOGS)/$$log.log" ]; then \
			echo "=== $$log ==="; \
			tail -5 "$(LOGS)/$$log.log"; \
			echo; \
		fi; \
	done
