"""Every spreadsheet column name. Rename here when Monica tells us her real ones."""

SHEETS = {
    "Inventory": ["site", "chip", "machines", "gpus_per_machine"],
    "Commitments": ["customer", "site", "chip", "count", "start", "end"],
    "Arrivals": ["site", "chip", "count", "date"],
    "Deals": ["brought_by", "end_customer", "chip", "count", "start", "weeks", "chance"],
    "Partners": ["name", "kind", "chips_allowed", "max_gpus"],
}
