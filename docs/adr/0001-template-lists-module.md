# 0001 Template lists: fixed values as constants in one module, names read from the template

## Status
accepted, 2026-12-10

## Context
The claim form (`template/expense-claim-template.xlsx`) accepts only the values of its dropdowns. The extraction prompt and parser (RCP-1B), the page (RCP-3) and the Excel writer (RCP-4) all validate against them. The fixed lists (29 categories, 15 countries of booking, 3 Chargeable options, the office currencies) change only when the form changes. The client and project names on the Lists sheet and the Validated-by cell are placeholders that an office replaces in its copy of the template.

## Decision
- `app/lists.py` is the one source of the template's lists. Python code imports it. The page calls `GET /api/categories`, `GET /api/countries`, `GET /api/chargeable-options` and `GET /api/lists`.
- The fixed lists are Python constants (`CATEGORIES`, `COUNTRIES_OF_BOOKING`, `CHARGEABLE_OPTIONS`, `OFFICE_CURRENCY`), together with `description_for(category)`. Tests compare them with the template's Lists sheet and data validations, so a template change that is not copied into the constants fails `make test`.
- Clients, projects and Validated-by are read from the template at run time by `read_template_lists()`: openpyxl in read-only mode, the workbook closed after the read, the result cached for the life of the process. The app never writes the template.
- `lists.py` imports no web framework. Only `main.py` maps it to HTTP.

## Consequences
- A change to the client or project names in the template takes effect after the app restarts, not on the next request.
- A new category, country or Chargeable option needs a template change and a constant change in the same pull request. The drift tests enforce this.
- The four routes follow the app's existing `/api/<name>` routes and return plain JSON, not the code standard's `/api/v1` path and `items` wrapper, because the repository predates the standard and the page reads these exact shapes.
- A missing or unreadable template makes `GET /api/lists` answer 500 until the file is fixed. The failure is not cached.

## Rejected alternatives
- Reading the workbook when `lists` or `main` is imported. The app would not start without the file, the test setup imports `main` for every test, and no test could pass in a made-up workbook.
- Reading categories, countries and Chargeable options from the template at run time. Template cell `Lists!B29` reads `Stationery ` with a trailing space, and RCP-1B needs the lists without opening a file.
