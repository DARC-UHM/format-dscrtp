[![Tests Status](https://darc-uhm.github.io/format-dscrtp/junit/junit.svg)](https://darc-uhm.github.io/format-dscrtp/junit/report.html)
[![Coverage Status](https://darc-uhm.github.io/format-dscrtp/coverage/coverage.svg)](https://darc-uhm.github.io/format-dscrtp/coverage/)
[![Issues](https://img.shields.io/github/issues/darc-uhm/format-dscrtp)](https://github.com/DARC-UHM/format-dscrtp/issues)

### Overview

This program compiles annotation data for a specified list of dives and outputs a .tsv file with formatted data for insertion into the DSCRTP database. An example of the expected output can be found in `reference/expected_output.tsv`.

The program gathers data from four sources:
- **HURLSTOR**: The majority of the data is gathered by directly accessing the VARS database on HURLSTOR. Fields specific to each record are filled out from the fields in VARS.
- **WoRMS**: Taxonomic data for animals is gathered by accessing the WoRMS database. The script automatically formats VARS concept names into scientific names that get a response from WoRMS. 
- **Dives.csv**: Any empty fields in this file will result in the corresponding field in the output file to be set to "NA". This file:
  - Contains a list of every dive along with some administrative information about each dive
  - Must be located at `reference/Dives.csv`, relative to the directory from which the user calls the script
  - Must have information about all of the dives that are to be processed
  - Is maintained manually
- **A list of video sequence names**: This is a file detailing which video sequence names to access in the HURL database. The path to this file is manually provided while running the script.

### Usage

_Requires Python ≥ 3.10_

1. Clone this repository.
2. Run `pip3 install -r requirements.txt`.
3. Optional: copy `config.example.ini` to `config.ini` and fill in the settings you don't want to type on every run, such as the output folder, the list of sequence names and the reporter. The script skips any question that `config.ini` answers and asks the rest. `config.ini` is git-ignored, so each computer keeps its own.
4. From the base directory run `python3 format_and_output.py` Note: the script must be run from the base directory, because it reads `reference/Dives.csv` from there.
5. The script will prompt `Name of output file (without the .tsv file extension):`. Enter any name.
6. The next prompt is `Path to folder of output files:`. Enter the path you want the formatted output files to be saved. This can be a full path (e.g. `/Users/[username]/Desktop`), a path starting with `~/`, or a path relative to the directory you ran the script from.
7. The next prompt is `Path to a list of sequence names:`. Enter the path to the list of dive sequences you want to process. You can use the example file in this repository `reference/test_sequences.csv` or use your own list of sequence names. The file is a CSV with a header row and the sequence names in the second column.
8. The next prompt is `Download highlight images? (y/n):`. Enter `y` to save highlight images to a `highlight-images` folder inside the output folder.
9. The next prompt is `Output regular annotations or localizations?`. Enter `r` for regular annotations or `l` for localizations. The prompt repeats until you enter one of these.
10. The next prompt is `Should the program load previously encountered concept names from saved file for a faster runtime?
(Y: Use the file; N: Use WoRMS and overwrite the file)`. If this is your first time running the script, no matter what you enter here, the script will use WoRMS to download current taxa information. This will take about 20 minutes, depending on the number of records to be processed. If you have run the script before, you can enter `y` to skip this process.
11. The last prompts are `Reporter name (Last, First):` and `Reporter email:`, for the Reporter and ReporterEmail columns. Setting these in `config.ini` saves typing them every time.
12. The script will run and output the formatted data as a tsv file. If there are any records to review, it also saves them to `warnings.tsv` in the output folder and asks whether to show them in the console (unless `show_warnings` is set in `config.ini`).

Notes: 
- Saved concepts are kept in `~/Library/Application Support/CTDProcess` on a Mac, `%LOCALAPPDATA%\CTDProcess` on Windows, and `~/.cache/CTDProcess` on Linux (or `$XDG_CACHE_HOME/CTDProcess` if that is set). To delete them, run `python3 clear_concepts_cache.py`.
- CTD and Nav data must be merged and linked before this script is run. This must be done locally at DARC by running the script `darc_merge_nav_ctd`

### Modifications and Updates

**Adding columns**: To add a new column to the output file, add the new column name to the desired location in the `HEADERS` variable in `util/constants.py`. (Columns that are only needed while processing, and shouldn't be written to the output file, are also listed in `INTERNAL_COLUMNS`.)

At this point, the output file should contain the newly added column in the correct place, with each field populated with `NA`. To populate the field with the correct data, modifications must be made to `format_and_output.py` and/or `annotation/annotation_row.py`.

_For columns with simple data that come directly from the VARS database with little or no modification:_ 

1. Go to the `set_simple_static_data` function declaration in `annotation/annotation_row.py` (line 30).
2. Anywhere inside the function, add a line that sets the value of the new column to the data from the JSON object received from VARS.

Example: We have added a column named `VideoTrackingID` that should contain the `video_reference_uuid` for each record. In the `set_simple_static_data` function, we can simply add the line 
```python
self.columns['VideoTrackingID'] = self.annotation['video_reference_uuid']
```
anywhere inside the function. The output file will now populate the field with the correct value.

_For more columns with more complicated data that requires modification after receipt from VARS:_

1. Create a new function in `annotation/annotation_row.py` that contains the logic to manipulate the data before adding it to the output file.
2. Add a call to this function in `format_and_output.py`, next to the other `annotation_row.set_...` calls in the main loop.

Example: We have added a column named `TimeElapsed` that should contain the time elapsed since the start of the video, formatted as HH:MM:SS. In `annotation/annotation_row.py`, we declare a new function

```python
def set_time_elapsed(self):
    time_elapsed_millis = self.annotation['elapsed_time_millis']
    seconds = round(time_elapsed_millis / 1000 % 60)
    minutes = math.floor(time_elapsed_millis / 60000 % 3600000 % 60)
    hours = math.floor(time_elapsed_millis / 3600000)
    formatted_time = '%02d:%02d:%02d' % (hours, minutes, seconds)
    self.columns['TimeElapsed'] = formatted_time
```

And in `format_and_output.py`, we call the function next to the other `annotation_row.set_...` calls

```python
...
annotation_row.set_bounding_box_uuid()
annotation_row.set_time_elapsed()
...
```

The output file will now populate the field with the correct value.

_Note_: adding a column changes the output, so the full-run tests in `test/test_full_run.py` will fail until you update their expected files with `UPDATE_EXPECTED=1 pytest test/test_full_run.py`.
