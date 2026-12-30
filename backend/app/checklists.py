from dataclasses import dataclass


@dataclass(frozen=True)
class ChecklistTask:
    key: str
    text: str
    repeat_minutes: int | None = None


CHECKLISTS: dict[tuple[str, str], tuple[ChecklistTask, ...]] = {
    ("concessions", "opening"): (
        ChecklistTask("overhead-lights", "Turn on the overhead circular lights by the kitchen."),
        ChecklistTask(
            "slushy-machine",
            "Set up the blue slushy machine: top two switches up, bottom four alternating; rotate-icon switches up and water-drop switches down.",
        ),
        ChecklistTask("second-slushy-machine", "Set the second slushy machine to ICE."),
        ChecklistTask(
            "popper",
            "Turn on Pop Clean and the Lights, Oil System Master, and Warmer switches. Wait for the beeps, pump oil twice, add kernels and salt, then keep the top closed while popping.",
        ),
        ChecklistTask("beer-taps", "Remove the plugs from the draft beer taps."),
        ChecklistTask(
            "drink-nozzles",
            "Pour out the nozzle water, rinse the nozzles, and put them on the Coca-Cola machines.",
        ),
        ChecklistTask(
            "unlock-coke-machines",
            "Unlock the Coke machines using the keys stored inside the machine.",
        ),
        ChecklistTask("coke-ice", "Fill each Coca-Cola machine with at least three buckets of ice."),
        ChecklistTask("nacho-warmer", "Turn on the nacho warmer and check the backup cheese and nachos."),
        ChecklistTask("candy-stock", "Check candy stock for the morning shows and restock as needed."),
        ChecklistTask(
            "supplies-stock",
            "Check cups, bags, and boxes under the counter; restock as needed.",
        ),
        ChecklistTask("counter-display", "Put cups, bags, and tubs in the concession selling slots."),
        ChecklistTask(
            "front-doors",
            "Unlock the two front doors 30 minutes before the first show.",
        ),
        ChecklistTask(
            "hallway-tvs",
            "Turn on the hallway TVs behind concessions and above the concession stand.",
        ),
        ChecklistTask(
            "butter-machines",
            "Turn on both butter machines and make sure both stations are clean.",
        ),
        ChecklistTask("concession-floor", "Sweep behind the stand and keep the floor clear of popcorn."),
        ChecklistTask("concession-counters", "Wipe down the counters and keep them clean."),
    ),
    ("concessions", "closing"): (
        ChecklistTask(
            "last-show-time",
            "Check the last movie start time. Concessions close 15 minutes after it starts; turn off the nacho warmer.",
        ),
        ChecklistTask(
            "slushy-close",
            "Set the blue slushy machine switches opposite the opening setup: top two down, bottom four alternating; rotate-icon switches up and water-drop switches down.",
        ),
        ChecklistTask("butter-close", "Clean the butter stations."),
        ChecklistTask("candy-racks", "Move the candy racks to the back counter at the end of the night."),
        ChecklistTask(
            "popper-close",
            "Turn off the popper 10 minutes after the last movie starts and begin its cleaning process.",
        ),
        ChecklistTask(
            "drink-machines-close",
            "Turn off the drink machines, remove the nozzles, place them in sanitizer water, and wipe under them.",
        ),
        ChecklistTask("candy-close-stock", "Check candy stock and restock if needed."),
        ChecklistTask(
            "supplies-close-stock",
            "Check cups, bags, and tubs under the counter and restock if needed.",
        ),
        ChecklistTask(
            "wipe-counters",
            "Wipe the front and back counters, lobby tables, and auditorium surfaces.",
        ),
        ChecklistTask(
            "concession-sweep",
            "Sweep sticky spots in the lobby, auditorium, and concession stand.",
        ),
        ChecklistTask(
            "back-area-sweep",
            "Sweep behind the concession stand and in the back area by the lockers.",
        ),
        ChecklistTask("popper-dishes", "Wash the dirty dishes from the popper."),
        ChecklistTask("mop-last", "Mop only after sweeping is finished."),
        ChecklistTask("dispensers", "Restock lids, straws, and napkin dispensers."),
        ChecklistTask("concession-lights", "Turn off the concession lights."),
    ),
    ("ushers", "opening"): (
        ChecklistTask(
            "parking-lot",
            "Walk the parking lot and pick up overnight trash (work in pairs).",
        ),
        ChecklistTask(
            "box-office-trash",
            "Check the box-office trash cans; empty and replace the bag if they are three-quarters full.",
        ),
        ChecklistTask(
            "movie-end-sheet",
            "Review the movie end sheet to plan busy and slower times during your shift.",
        ),
        ChecklistTask(
            "opening-clean",
            "Check restrooms, lobby, and hallways; ask a manager to check the cleaning afterward.",
        ),
        ChecklistTask("lobby-rounds", "Check and tidy the lobby.", repeat_minutes=20),
        ChecklistTask("soda-boxes", "Make sure all soda boxes are full."),
        ChecklistTask("empty-soda-boxes", "Replace any empty soda boxes immediately."),
        ChecklistTask("ice-bins", "Check every ice bin; keep at least three buckets in each machine."),
        ChecklistTask("cardboard", "Break down cardboard boxes and take them to the recycling dumpster."),
        ChecklistTask(
            "garbage-bags",
            "Remove garbage bags that are half-full or appear full.",
        ),
        ChecklistTask(
            "sweep-building",
            "Walk the building with a broom and dustpan and sweep up debris.",
        ),
        ChecklistTask("restroom-rounds", "Check and tidy the restrooms.", repeat_minutes=20),
    ),
    ("ushers", "closing"): (
        ChecklistTask("theaters", "Make sure all theaters are clean."),
        ChecklistTask(
            "trash-cans",
            "Check interior and exterior trash cans; empty if three-quarters full and replace the bags.",
        ),
        ChecklistTask(
            "dumpster-doors",
            "Make sure exterior dumpster doors are closed and not blocking traffic.",
        ),
        ChecklistTask(
            "bathrooms",
            "Clean all bathrooms; sweep the floors and wipe the counters.",
        ),
        ChecklistTask(
            "parking-hallways",
            "Check the parking lot and hallways (work in pairs).",
        ),
        ChecklistTask(
            "lobby-hallway-sweep",
            "Spot-sweep the lobby and hallways.",
        ),
        ChecklistTask(
            "spot-mop",
            "Spot-mop sticky lobby and auditorium areas; use the wet-floor caution sign.",
        ),
        ChecklistTask("ice-machine", "Refill the ice machine."),
        ChecklistTask("door-handles", "Wipe down the handles on all doors."),
        ChecklistTask("lobby-tables", "Wipe down the tables and chairs in the lobby."),
        ChecklistTask("locker-area", "Sweep the back area by the lockers."),
        ChecklistTask("mop-after-sweep", "Mop after the back area has been swept."),
        ChecklistTask(
            "concessions-help",
            "After your closing duties are done, ask Concessions if they need help closing.",
        ),
        ChecklistTask("manager-checkout", "Check with a manager before clocking out."),
    ),
}


def position_key(position_name: str) -> str | None:
    normalized = position_name.strip().casefold()
    if normalized == "concessions":
        return "concessions"
    if normalized in {"usher", "ushers"}:
        return "ushers"
    return None


def position_label(key: str) -> str:
    return "Concessions" if key == "concessions" else "Ushers"
