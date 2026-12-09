"""
File: cli.py
CSC-44102-2026-Coursework
Author: X9J77

The command line interface for the plant watering tracker. It shows a table of plants,
and lets the user add, edit, water and remove plants. It also lets the user import and
export plants to a JSON file.

GenAI acknowledgement:
I acknowledge that i have used Claude Sonnet 5.5 to review a draft of my work and provide feedback
https://claude.ai
"""

import os
import sys
from dataclasses import dataclass
from datetime import date

import core

# Terminal colour codes. Only used if the terminal supports it and NO_COLOR is not set
ANSI_CODES = {"red": "\033[31m", "amber": "\033[33m", "blue": "\033[34m"}
ANSI_RESET = "\033[0m"
# The number of watering history lines to show on the details screen. The rest are hidden until the user types 'history'
HISTORY_SHOWN = 10

@dataclass
class View:
    """
    Represents the view settings for the table display.
    """
    sort_column: str = "id"
    descending: bool = False
    search: str = ""
    location: str = ""
    today_only: bool = False

def colour(text: str, state: core.WaterState) -> str:
    """
    Terminal text state colour
    Only colour if the terminal supports it and NO_COLOR is not set
    """
    name = core.STATE_COLOUR[state]
    
    if name is None or not sys.stdout.isatty() or "NO_COLOR" in os.environ:
        return text
    return f"{ANSI_CODES[name]}{text}{ANSI_RESET}"


def print_table(plants: list[core.Plant], today: date) -> None:
    """
    Prints the plants in table format, each row is coloured according to its water state.
    The table is sorted by the view settings.
    The coloumn witdhs match the maximum lengths of the data, so the table is always aligned.
    """
    
    heading = (f"{'ID':<4}  {'Name':<20}  {'Age':<9}  {'Type':<12}  "
               f"{'Location':<{core.MAX_LOCATION}}  {'Next Water'}")
    print()
    print(heading)
    print("-" * len(heading))
    
    if not plants:
        print("No plants yet, Type add to add a new plant.")
    for plant in plants:
        age = core.format_age(*core.age_of(plant.acquired, today)) 
        row = (f"{core.format_id(plant.id):<4}  {plant.name:<20}  {age:<9}  "
               f"{plant.plant_type:<12}  {plant.location:<{core.MAX_LOCATION}}  "
               f"{core.format_next_water(plant, today)}")
        print(colour(row, core.water_state(plant, today)))
        
    print("-" * len(heading))
    print(core.status_line(plants, today))
    print()
    
def describe_filter(view: View, shown: int, total: int) -> str:
    """
    A line saying what is being hidden, or "" if nothing is.
    """
    reasons = []
    
    if view.search:
        reasons.append(f'find "{view.search}"')
    if view.location:
        reasons.append(f"location {view.location}")
    if view.today_only:
        reasons.append("today view")
    if not reasons:
        return ""
    
    return f"Showing {shown} of {core.plural(total, 'plant')} ({', '.join(reasons)}). Type all to clear."

def describe_order(view: View) -> str:
    """
    Says how the rows are ordered
    """
    if view.today_only:
        return "Ranked by urgency"
    return f"sorted by: {view.sort_column}{' (desc)' if view.descending else ''}"

def draw_table_screen(plants: list[core.Plant], shown: list[core.Plant], view: View, today: date) -> None:
    """
    Draws the table, then what is hidden, + the counts and rows are ordered 
    """
    if shown:
        print_table(shown, today)
    else:
        print()
        if not plants:
            print("No plants yet. Type add to add one")
        elif view.today_only and not (view.search or view.location):
            print("Nothing needs attention today.")
        else:
            print("No plants match")
    filter_line = describe_filter(view, len(shown), len(plants))
    
    if filter_line:
        print(filter_line)
    print(f"{core.status_line(plants, today)}   |   {describe_order(view)}")
    print()

def parse_command(line: str) -> tuple[str, str]:
    """
    Split what the user typed into a command word and the rest. 
    E.g "water 1" gives ("water", "1").
    """
    parts = line.strip().split(None, 1)
    word = parts[0].lower() if parts else ""
    rest = parts[1] if len(parts) > 1 else ""
    return word, rest
    

def ask (prompt: str, parser):
    """
    Asks a question and parse the answer. Repeat until the answer is valid.
    """
    while True:
        try:
            return parser(input(prompt))
        except core.ValidationError as e:
            print(f" {e.message}")
            

def add_screen(conn) -> None:
    """
    Asks for the details of a new plant and add it to the database
    """
    
    name = ask("Name: ", core.parse_name)
    plant_type = ask("Type: ", core.parse_type)
    location = ask("Location: ", core.parse_location)
    interval_days = ask("Water every how many days? ", core.parse_interval_days)
    years = ask("How many years old is the plant? ", core.parse_age_years)
    months = ask("How many months old is the plant? ", core.parse_age_months)
    acquired = core.acquired_from_age(years, months, date.today())
    plant = core.add_plant(conn, name, plant_type, location, interval_days, acquired)
    print(f"Added {plant.name}.")
    
def water_plant(conn, plant: core.Plant, date_text: str) -> str:
    """
    Marks a plant as watered and returns the line to show
    """   
    today = date.today()
    when = core.parse_watering_date(date_text, today) if date_text.strip() else today
    if core.add_watering(conn, plant.id, when):
        return f"Watered {core.format_id(plant.id)} {plant.name} on {core.format_date(when)}."
    return f"Already recorded for {core.format_date(when)}. Nothing was changed."
    
def water_command(conn, rest: str) -> str:
    """
    Handle water <ID> [date]. 
    No date means today
    """
    id_text, _, date_text = rest.strip().partition(" ")
    plant = core.get_plant(conn, core.parse_plant_id(id_text))
    today = date.today()
    when = core.parse_watering_date(date_text, today) if date_text.strip() else today
    
    if core.add_watering(conn, plant.id, when):
        return f"Watered {core.format_id(plant.id)} {plant.name} on {core.format_date(when)}."
    return f"Already recorded for {core.format_date(when)}. Nothing was changed."

def confirm(prompt: str) -> bool:
    """
    Ask yes or no, only yes counts
    """
    return input(prompt).strip().lower() == "yes"

#*************************************************
# Details Screen
#
# draws the details of one plant, and lets the user
# edit, water, see history or remove it
#*************************************************

def draw_details_screen(plant: core.Plant, history: list[date], today: date) -> None:
    """
    Shows one plant's details and its most recent waterings.
    """
    print()
    print(f"PLANT {core.format_id(plant.id)} - {plant.name}")
    print()
    
    for label, value in core.details_rows(plant, today):
        print(f"{label:<14}{value}")
    print()
    print(f"History ({core.plural(len(history), 'watering')})")
    
    for when in history[:HISTORY_SHOWN]:
        print(f"  {core.format_date(when)}")
        
    if len(history) > HISTORY_SHOWN:
        print(f"  ... and {len(history) - HISTORY_SHOWN} earlier. Type history to list them all.")
    print("-" * 60)
    print("edit   water [date]   history   remove   back")

def show_history(plant: core.Plant, history: list[date]) -> None:
    """
    List watering history of one plant
    """
    print()
    print(f"HISTORY {core.format_id(plant.id)} - {plant.name} ({core.plural(len(history), 'watering')})")
    
    for when in history:
        print(f" {core.format_date(when)}")

def remove_plant(conn, plant: core.Plant, history: list[date]) -> bool:
    """
    Deletes a plant after a typed yes. Return true if deleted
    """
    print (f" This permanently deletes {core.format_id(plant.id)} {plant.name}"
           f" and its {core.plural(len(history), 'watering')}.")
    
    if not confirm("Type yes to delete it: "):
        return False
    core.delete_plant(conn, plant.id)
    return True

def details_screen(conn, plant_id: int) -> str:
    """
    Shows one plant until the user goes back. Returns a message to show 
    on the table screen, or if nothing to show.
    """
    message = ""
     
    while True: 
        # Reloadeds each time, so edits appear without refresh
        plant = core.get_plant(conn, plant_id)
        history = core.get_history(conn, plant_id)
        draw_details_screen(plant, history, date.today())
        if message:
            print(message)
            message = ""
        word, rest = parse_command(input(f"plant {core.format_id(plant_id)}> "))
        
        try:
            if word == "edit":
                message = edit_screen(conn, plant)
            elif word == "water":
                message = water_plant(conn, plant, rest)
            elif word == "history":
                show_history(plant, history)
            elif word == "remove":
                if remove_plant(conn, plant, history):
                    return f"Removed {core.format_id(plant.id)} {plant.name} and its history."
                message = "Nothing was changed."
            elif word == "back":
                return ""
            elif word:
                message = "Type edit, water, history, remove or back."
        except core.ValidationError as error:
            message = f"  ! {error}"

#******************************************************
# Edit Screen
#
# Lets the user edit one plant, and save or cancel the changes
# Asks for each field, and shows the changes as old -> new
#******************************************************


# The fields that can be edited, and how to ask for them
EDIT_FIELDS = {
    "1": (("name", "New name: ", core.parse_name),),
    "2": (("plant_type", "New type: ", core.parse_type),),
    "3": (("location", "New location: ", core.parse_location),),
    "4": (("interval_days", "Water every how many days? ", core.parse_interval_days),),
    "5": (("age_years", "Age, whole years (0 if under a year): ", core.parse_age_years),
          ("age_months", "Age, extra months (0 - 11): ", core.parse_age_months)), 
}

def field_lines(fields: dict) -> list[tuple[str, str]]:
    """
    The five lines of the edit screen
    """
    age = f"{core.plural(fields['age_years'], 'year')} {core.plural(fields['age_months'], 'month')}"
    return [
        ("Name", fields["name"]),
        ("Type", fields["plant_type"]), 
        ("Location", fields["location"]),
        ("Water every", core.plural(fields["interval_days"], "day")),
        ("Age", age),
    ]

def draw_edit_screen(plant: core.Plant, original: dict, working: dict) -> None:
    """
    Shows the fields, making each change as 'old -> new' .
    """
    print()
    print(f"EDIT {core.format_id(plant.id)} - {plant.name}")
    print()
    lines = zip(field_lines(original), field_lines(working))
    
    for number, ((label, before), (_, after)) in enumerate(lines, start=1):
        value = before if before == after else f"{before}  ->  {after} *"
        print(f"{number}  {label:<14}{value}")
    print("-" * 60)
    print("<number> change that field   save   cancel")

        
def edit_screen(conn, plant: core.Plant) -> str:
    """ 
    Edit one plant, and retruns a message for the details screen. The screen
    works on a copy of the plant's values. No database changes happen ultil 
    it is saved. If the user cancels, nothing is changed. If the user saves, the plant is updated.
    """
    today = date.today()
    original = core.plant_to_fields(plant, today)
    working = dict(original)
    
    while True:
        draw_edit_screen(plant, original, working)
        word, _ = parse_command(input(f"edit {core.format_id(plant.id)}> "))
        
        if word in EDIT_FIELDS:
            answers = {field: ask(prompt, parser) for field, prompt, parser in EDIT_FIELDS[word]}
            working.update(answers)
        elif word == "save":
            if working == original:
                return "No changes were made."
            core.update_plant(conn, core.make_plant(working, today, original=plant))
            return f"Saved changes to {core.format_id(plant.id)} {working['name']}."
        elif word == "cancel":
            return "Cancelled. nothing was changed"
        elif word:
            print("Type a number, save or cancel")
            
##################################################################
#   Main Screen commands
#   
#   Displays the table, and lets the user add, water, sort, find, 
#   filter by location, import and export plants.
##################################################################

def sort_command(view: View, rest: str) -> None:
    """ 
    Handle 'sort <column> [desc]'.
    """
    args = rest.lower().split()
    
    if not args or args[0] not in core.SORT_KEYS or args[1:] not in ([], ["desc"], ["asc"]):
        raise core.ValidationError(
            "command", f"Use: sort <column> [desc]. Columns: {', '.join(core.SORT_KEYS)}.")
        
    view.sort_column = args[0]
    view.descending = args[1:] == ["desc"]
    
    if view.today_only:
        print("  The today view is always ranked by urgency. Type all to see the sorted table")

def location_command(conn, view: View, rest: str) -> None:
    """
    Handle 'location <name>': and only show the plants in that location.
    """
    wanted = " ".join(rest.split())
    
    if not wanted:
        raise core.ValidationError("command", "Use: location <name>, for example location kitchen.")
    known = core.known_locations(core.get_all_plants(conn))
    matches = [name for name in known if name.casefold() == wanted.casefold()]
    # Match without case, so the user can type "kitchen" and it will match "Kitchen"
    
    if not matches:
        options = ", ".join(known) if known else "no plants yet"
        raise core.ValidationError("location", f"No plants in {wanted}. Locations: {options}.")
    view.location = matches[0]
    
def print_locations(summeries: list[core.LocationSummary]) -> None:
    """
    Prints one row per location: how many plants, how many are due, and overdue
    """
    width = core.MAX_LOCATION
    heading = f"{'Location':<{width}}  {'Plants':>6}  {'Due today':>9}  {'Overdue':>7}"
    print()
    print(heading)
    print("-" * len(heading))
    
    if not summeries:
        print("No plants yet. Please add one")
    for row in summeries:
        print(f"{row.location:<{width}}  {row.plants:>6}  {row.due_today:>9}  {row.overdue:>7}")
    print("-" * len(heading))
    total = [sum(getattr(row, name) for row in summeries) for name in ("plants", "due_today", "overdue")]
    print(f"{'Total':<{width}}  {total[0]:>6}  {total[1]:>9}  {total[2]:>7}")

def clean_path(text: str) -> str:
    """
    Turns what the user typed into a file path
    """
    return os.path.expanduser(text.strip().strip("\"'"))

def import_command(conn, rest: str) -> None:
    """
    Handles 'import <file>'. And checks the whole file, then adds its plants after a typed yes
    """
    path = clean_path(rest)
    
    if not path:
        raise core.ValidationError(
            "command", "Use: import <file>.")
        
    try:
        plants = core.read_import_file(path, date.today())
    except core.ImportFailed as failure:
        print(f"Nothing was imported. {core.plural(len(failure.errors), 'problem')} found in {path}:")
        for problem in failure.errors:
            print(f"    ! {problem}")
        return
    
    if confirm(f"{core.plural(len(plants), 'plant')} found in {path}. Type yes to import: "):
        count = core.import_plants(conn, plants)
        print(f"Imported {core.plural(count, 'plant')}.")
    else:
        print("Nothing was imported.")
        

def export_command(conn, rest: str) -> None:
    """Handle `export <file>`: write every plant and its history to a JSON file."""
    path = clean_path(rest)
    
    if not path:
        raise core.ValidationError(
            "command", "Use: export <file>, for example export my_plants.json.")
        
    if os.path.exists(path) and not confirm(f"{path} already exists. Type yes to replace it: "):
        print("Nothing was exported.")
        return
    
    count = core.export_plants(conn, path)
    print(f"Exported {core.plural(count, 'plant')} to {path}.")

def find_command(view: View, rest: str) -> None:
    """
    Handles 'find <text>' : shows only plants whos name or location contains the text
    """
    
    if not rest.strip():
        raise core.ValidationError("command", "Use: find <text>.")
    view.search = " ".join(rest.split())
    
def clear_view(view: View) -> None:
    """
    Handles all the commands that clear the view: all, today, location, find
    """
    view.search = ""
    view.location = ""
    view.today_only = False
    
def main() -> None:
    """
    Show the table, read a comment, repeat until the user types 'Quit'.
    
    """
    
    if os.name == "nt":
        os.system("")   #Windows terminal colour support
    conn = core.connect()
    view = View()
    
    while True:
        today = date.today()
        plants = core.get_all_plants(conn)
        shown = core.visible_plants(
            plants, today,
            search=view.search,
            location=view.location,
            today_only=view.today_only,
            sort_column=view.sort_column,
            descending=view.descending,
        )
        
        draw_table_screen(plants, shown, view, today)
        print("<ID> open | add | water <ID> [date] | sort <column> [desc] | find <text>")
        print("location <name> | locations | today | all | import <file> | export <file>")
        word, rest = parse_command(input("quit > "))
        
        try:
            if word.isdigit():
                message = details_screen(conn, core.parse_plant_id(word))
                if message:
                    print(message)
            elif word == "add":
                add_screen(conn)
            elif word == "water":
                print(water_command(conn, rest))
            elif word == "sort":
                sort_command(view, rest)
            elif word == "find":
                find_command(view, rest)
            elif word == "location":
                location_command(conn, view, rest)
            elif word == "locations":
                print_locations(core.location_summary(plants, today))
            elif word == 'import':
                import_command(conn, rest)
            elif word == "export":
                export_command(conn, rest)
            elif word == "today":
                view.today_only = True
            elif word == "all":
                clear_view(view)
            elif word == "quit":
                break
            elif word:
                print("Unknown command. Use an ID, add, water, sort, find, location, locations, today, all or quit.")
        except (core.ValidationError, core.PlantNotFound) as error:
            print(f"  ! {error}")
            
    conn.close()


if __name__ == "__main__":
    main()