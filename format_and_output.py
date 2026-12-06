"""
This script is used to retrieve all annotations for a specified list of dives from VARS and reformat them into
Deep Sea Corals Research and Technology Program's submission format.

The basic program structure:

1) For each dive in the specified list, get the dive information from Dives.csv.
2) For each dive in the specified list, get every annotation for the dive from VARS.
3) For each annotation in the dive, load the annotation data and update the taxon info from WoRMS (optional).
4) For each annotation, merge the annotation data, the dive information, and the WoRMS information.
5) Perform merging and checks (e.g. remove duplicate records and populate 'associated taxa' fields).
6) Output a formatted .tsv file.
"""

import json
import csv
import os
import requests
import sys
from dataclasses import dataclass

from util.functions import *
from annotation.annotation_row import AnnotationRow
from concept.concept_handler import *
from util.terminal_output import Color, Messages

OUTPUT_FILE_NAME = ''
OUTPUT_FILE_PATH = '/Users/darc/Desktop/AnnotationExtracts'
SEQUENCE_NAMES_PATH = '/Users/darc/workspace/format-dscrtp/reference/test_sequences.csv'
SAVE_HIGHLIGHT_IMAGES = False
REPORTER = 'Bingo, Sarah'
REPORTER_EMAIL = 'sarahr6@hawaii.edu'

"""#####################################################################################################################
If you need to run this script multiple times (e.g. for testing or troubleshooting), you can hardcode names and file
paths here so you don't have to enter them in the CLI every time. If these are left blank, the script will prompt you
to enter this information at runtime. If you don't want to use the hardcoded values, simply comment out this block of
code. """

# the name of the output file without the .tsv extension, e.g. 'NA134'
# OUTPUT_FILE_NAME = 'test'
# path where you want the output file to be saved, e.g. '/Volumes/maxarray2/varsadditional/AnnotationExtracts'
# OUTPUT_FILE_PATH = '/Users/darc/Desktop'
# path to a csv of the sequence names, e.g. '/Users/darc/Documents/GitHub/Format-Output/reference/test_sequences.csv'
# SEQUENCE_NAMES_PATH = '/Users/darc/workspace/format-dscrtp/reference/test_sequences.csv'

"""##################################################################################################################"""


@dataclass
class Config:
    """ The choices made at the start of a run. """
    output_file_name: str
    output_file_path: str
    sequence_names_path: str
    save_highlight_images: bool
    output_type: str  # 'r' for regular annotations, 'l' for localizations
    load_concepts: bool


def main():
    dive_info_headers, dive_info = load_dive_info()
    options = prompt_for_options()

    phylogeny_cache_folder = get_phylogeny_cache_folder()
    concepts = load_saved_concepts(phylogeny_cache_folder) if options.load_concepts else {}
    sequence_names = load_sequence_names(options.sequence_names_path)

    # make sure every dive exists in Dives.csv before starting so a missing dive doesn't stop a long run
    dive_rows = match_dives(sequence_names=sequence_names, dive_info=dive_info)

    # GeoForm: declaring here so val is saved across multiple annotations AND multiple dives
    # (this is only updated once per major change in VARS)
    current_cmecs_geo_form = NULL_VAL_STRING

    full_report_records = []  # list of every concept formatted for final output
    warning_messages = []  # list of items to review (QA/QC)

    if options.load_concepts:
        print(Messages.DIVE_HEADER)

    for dive_name in sequence_names:
        report_records, current_cmecs_geo_form = process_dive(
            dive_name=dive_name,
            dive_row=dive_rows[dive_name],
            dive_info_headers=dive_info_headers,
            concepts=concepts,
            options=options,
            current_cmecs_geo_form=current_cmecs_geo_form,
            warning_messages=warning_messages,
        )
        # Add this formatted dive to the full list of report associate_records
        full_report_records += report_records

    # Save everything to output file
    print('\nSaving output file...')
    with open(os.path.join(phylogeny_cache_folder, 'concepts.json'), 'w') as file:
        json.dump(concepts, file)

    write_output_file(full_report_records=full_report_records, options=options)
    print(f'\n{Color.YELLOW}There are {len(warning_messages)} warning messages.{Color.END}\n')

    if len(warning_messages) > 0:
        write_warnings_file(warning_messages=warning_messages, output_file_path=options.output_file_path)
        offer_to_show_warnings(warning_messages=warning_messages)


def get_phylogeny_cache_folder() -> str:
    """
    Gets the folder where cache files are saved, creating it if needed.
    """
    if os.name == 'nt':
        base_folder = os.getenv('LOCALAPPDATA') or os.path.expanduser('~\\AppData\\Local')
    elif sys.platform == 'darwin':
        base_folder = os.path.expanduser('~/Library/Application Support')
    else:
        xdg_cache_home = os.getenv('XDG_CACHE_HOME')
        # the XDG spec says a relative path should be ignored
        base_folder = xdg_cache_home if xdg_cache_home and os.path.isabs(xdg_cache_home) else os.path.expanduser('~/.cache')
    phylogeny_cache_folder = os.path.join(base_folder, 'CTDProcess')
    os.makedirs(phylogeny_cache_folder, exist_ok=True)
    print(f'\n{Color.BOLD}Saved cache files located in:{Color.END} {Color.UNDERLINE}{phylogeny_cache_folder}{Color.END}')
    return phylogeny_cache_folder


def load_dive_info() -> tuple[list[str], list[list[str]]]:
    """
    Loads info from Dives.csv: Dives.csv must be in the same directory that the script was called. This file must be
    up to date with all video sequences listed in the input file.
    """
    dive_info = []  # the script's copy of Dives.csv
    with open('reference/Dives.csv', 'r', encoding='utf-8') as dive_csv:
        reader = csv.reader(dive_csv)
        dive_info_headers = next(reader)
        for row in reader:
            dive_info.append(row)
    return dive_info_headers, dive_info


def prompt_for_options() -> Config:
    """
    Asks for the options for this run, skipping the questions that have hardcoded values at the top of this file.
    """
    output_file_name = OUTPUT_FILE_NAME or input('Name of output file (without the .tsv file extension: ')
    # Paths are made absolute here, so relative paths and '~' are read from the folder the script was started in
    output_file_path = OUTPUT_FILE_PATH or input('Path to folder of output files: ').strip()
    output_file_path = os.path.abspath(os.path.expanduser(output_file_path))
    sequence_names_path = SEQUENCE_NAMES_PATH or input('Path to a list of sequence names: ').strip()
    sequence_names_path = os.path.abspath(os.path.expanduser(sequence_names_path))
    save_highlight_images = SAVE_HIGHLIGHT_IMAGES or input('Download highlight images? (y/n): ').lower() in ['y', 'yes']

    # Decide whether to output only localizations or only regular annotations
    output_type = ''
    while output_type not in ['r', 'l']:
        output_type = input('Output regular annotations or localizations? '
                            '(enter "r" for regular or "l" for localizations): ').strip().lower()

    # Decide whether to load or overwrite concepts
    load_concepts = input(Messages.LOAD_CONCEPTS_PROMPT).lower() in ['y', 'yes']

    return Config(
        output_file_name=output_file_name,
        output_file_path=output_file_path,
        sequence_names_path=sequence_names_path,
        save_highlight_images=save_highlight_images,
        output_type=output_type,
        load_concepts=load_concepts,
    )


def load_saved_concepts(phylogeny_cache_folder: str) -> dict:
    """
    Loads the concepts saved by the last run.
    """
    try:
        with open(os.path.join(phylogeny_cache_folder, 'concepts.json')) as file:
            return json.load(file)
    except FileNotFoundError:
        print('No concepts file found, using WoRMS instead.')
        return {}


def load_sequence_names(sequence_names_path: str) -> list:
    """
    Loads the list of video sequence names to query.

    :param str sequence_names_path: Path to a CSV file with a header row and the sequence names in the second column.
    :return list: The sequence names.
    """
    sequence_names = []  # list of video sequences numbers to query VARS API

    with open(sequence_names_path, 'r') as seq_names_file:
        seq_reader = csv.reader(seq_names_file)
        next(seq_reader)  # skip the header row
        for row in seq_reader:
            sequence_names.append(row[1])
    return sequence_names


def match_dives(sequence_names: list, dive_info: list) -> dict:
    """
    Finds each dive's row in Dives.csv.
    """
    dive_rows = {}  # {dive name: Dives.csv row}
    missing_dives = []
    for dive_name in sequence_names:
        dive_row = find_dive_row(dive_name=dive_name, dive_info=dive_info)
        if dive_row:
            dive_rows[dive_name] = dive_row
        else:
            missing_dives.append(dive_name)
    if missing_dives:
        print(Messages.dives_not_found(dive_names=missing_dives))
        sys.exit(1)

    return dive_rows


def process_dive(dive_name: str,
                 dive_row: list,
                 dive_info_headers: list,
                 concepts: dict,
                 options: Config,
                 current_cmecs_geo_form: str,
                 warning_messages: list) -> tuple:
    """
    Fetches a dive's annotations and turns them into output records. Looks up concepts that aren't in `concepts` yet and
    adds them to it.
    """
    first_round = True  # to print header in terminal
    report_records = []  # array of concepts records for the dive

    if options.load_concepts:
        print(f'{Color.BOLD}%-35s{Color.END}' % dive_name, end='')
        sys.stdout.flush()
    else:
        print(f'\nFetching annotations for {Color.CYAN}{dive_name}{Color.END}')

    if options.save_highlight_images:  # create folder for highlight images
        os.makedirs(os.path.join(options.output_file_path, 'highlight-images'), exist_ok=True)

    report_json = fetch_dive(dive_name)

    # Set all blank values to the null val string
    for i in range(len(dive_row)):
        if dive_row[i] == '':
            dive_row[i] = NULL_VAL_STRING
    dive_dict = dict(zip(dive_info_headers, dive_row))

    if options.load_concepts:
        print('%-30s' % len(report_json['annotations']), end='')
        sys.stdout.flush()
    else:
        print(f'{len(report_json["annotations"])} annotations found')

    # sort objects by uuid - this is so the final output can match the expected output for easier testing
    report_json['annotations'].sort(key=extract_uuid)
    # Sort json objects by time
    report_json['annotations'].sort(key=extract_time)

    if dive_dict['LocationAccuracy'] == NULL_VAL_STRING:
        warning_messages.append([
            dive_name, 'NA', 'NA',
            f'{Color.YELLOW}No location accuracy found{Color.END} - Add to {Color.UNDERLINE}Dives.csv{Color.END}'
        ])

    if dive_dict['WebSite'] == NULL_VAL_STRING:
        warning_messages.append([
            dive_name, 'NA', 'NA',
            f'{Color.YELLOW}No website found{Color.END} - Add to {Color.UNDERLINE}Dives.csv{Color.END}'
        ])

    dive_video_timestamps = get_video_time_ranges(media_list=report_json['media'])

    # iterate through all annotations for the dive and fill out the fields required by DSCRTP
    for annotation in report_json['annotations']:
        if options.output_type == 'r':  # only output regular annotations
            if annotation.get('group') == 'localization':
                continue  # skip annotations in the 'localization' group
        else:  # only output localizations
            if annotation.get('group') != 'localization':
                continue  # skip annotations not in the 'localization' group
        concept_name = annotation['concept']

        annotation_row = AnnotationRow(
            annotation=annotation,
            reporter=REPORTER,
            reporter_email=REPORTER_EMAIL
        )  # object to store all annotation information

        # populate simple data from annotation & Dives.csv
        annotation_row.set_sample_id(dive_name=dive_name)
        annotation_row.set_simple_static_data()
        annotation_row.set_ancillary_data(warning_messages=warning_messages)
        annotation_row.set_dive_info(dive_info=dive_dict)

        # get concept info: check WoRMS if specified by user OR if concept info missing from save file
        if concept_name != 'none':
            if concept_name not in concepts:  # if concept name not in saved concepts file, search WoRMS
                if first_round:  # for printing worms header
                    first_round = False
                    print(Messages.WORMS_HEADER)
                concepts[concept_name] = fetch_concept_info(concept_name=concept_name, warning_messages=warning_messages)

            annotation_row.set_concept_info(concepts=concepts, warning_messages=warning_messages)  # populate annotation row object with concept info

        current_cmecs_geo_form = update_cmecs_geo_form(annotation=annotation, current_cmecs_geo_form=current_cmecs_geo_form)

        # populate the rest of the annotation data
        annotation_row.set_media_type(media_type=get_media_type(annotation_row.recorded_time.timestamp, dive_video_timestamps))
        annotation_row.set_id_comments()
        annotation_row.set_indv_count_and_cat_abundance()
        annotation_row.set_size(warning_messages=warning_messages)
        annotation_row.set_condition_comment(warning_messages=warning_messages)
        annotation_row.set_comments_and_sample()
        annotation_row.set_cmecs_geo(cmecs_geo=current_cmecs_geo_form)
        annotation_row.set_habitat(warning_messages=warning_messages)
        annotation_row.set_upon()
        annotation_row.set_id_ref(warning_messages=warning_messages)
        annotation_row.set_image_paths(
            download_highlight_images=options.save_highlight_images,
            output_file_path=os.path.join(options.output_file_path, 'highlight-images'),
            warning_messages=warning_messages,
        )
        annotation_row.set_bounding_box_uuid()

        record = [annotation_row.columns[x] for x in HEADERS]  # convert to list
        report_records.append(record)  # append annotation to a list of all annotations from this dive

    # find associates and hosts
    find_associated_taxa(report_records=report_records, concepts=concepts, warning_messages=warning_messages)

    # remove duplicates (ie records with matching id reference numbers)
    dupes_removed = collapse_id_records(report_records=report_records)

    if options.load_concepts:
        print('%-30s' % str(dupes_removed), end='')
        sys.stdout.flush()
    else:
        print(f'\n{str(dupes_removed)} duplicate records removed')

    translate_substrate_names(report_records=report_records, concepts=concepts)

    print(f'{Color.GREEN}Complete{Color.END}')
    return report_records, current_cmecs_geo_form


def fetch_dive(dive_name: str) -> dict:
    """
    Gets every annotation and media item for a dive from HURLSTOR.
    """
    with requests.get(f'http://hurlstor.soest.hawaii.edu:8086/query/dive/{dive_name.replace(" ", "%20")}') as r:
        return r.json()


def get_video_time_ranges(media_list: list) -> list[list[datetime]]:
    """
    Gets the start time and end time of each video (to use later to check whether an annotation falls inside a video).
    """
    dive_video_timestamps = []
    for media in media_list:
        # the second check here can be removed if we need to consider clips longer than 10 minutes
        #                                     ↓           remove me               ↓
        if 'image' not in media['video_name'] and media['duration_millis'] > 600000:  # 600000 millis = 10 mins
            start_time = parse_datetime(media['start_timestamp'])
            dive_video_timestamps.append([start_time, start_time + timedelta(milliseconds=media['duration_millis'])])
    return dive_video_timestamps


def fetch_concept_info(concept_name: str, warning_messages: list) -> dict:
    """
    Looks up a concept in WoRMS and the VARS knowledge base.
    """
    concept = Concept(concept_name=concept_name)
    cons_handler = ConceptHandler(concept=concept)
    cons_handler.fetch_worms()
    cons_handler.fetch_vars_synonyms(warning_messages=warning_messages)
    return {
        'scientific_name': concept.scientific_name,
        'aphia_id': concept.aphia_id,
        'authorship': concept.authorship,
        'synonyms': concept.synonyms,
        'taxon_rank': concept.taxon_rank,
        'taxon_ranks': concept.taxon_ranks,
        'descriptors': concept.descriptors,
        'vernacular_name': concept.vernacular_names
    }


def update_cmecs_geo_form(annotation: dict, current_cmecs_geo_form: str) -> str:
    """
    Updates the current CMECS geoform if the annotation has a new megahabitat or habitat. The geoform carries over to
    the following annotations (and dives), since it is only recorded when it changes.
    """
    # update megahabitat
    if get_association(annotation, 'megahabitat'):
        current_cmecs_geo_form = get_association(annotation, "megahabitat")["to_concept"]
    # update habitat
    if get_association(annotation, 'habitat'):
        current_cmecs_geo_form = f'{current_cmecs_geo_form.split(",")[0]}, ' \
                                  f'{get_association(annotation, "habitat")["to_concept"]}'
    return current_cmecs_geo_form


def get_media_type(recorded_time: datetime, dive_video_timestamps: list) -> str:
    """
    Checks whether an annotation was recorded during one of the dive's videos.
    """
    for start_time, end_time in dive_video_timestamps:
        if start_time <= recorded_time <= end_time:
            return 'video observation'
    return 'still image'


def translate_substrate_names(report_records: list, concepts: dict):
    """
    Translates substrate (upon) names - this must be done after finding the associated taxa (relies on concept name).
    """
    for record in report_records:
        if record[SUBSTRATE] == 'organism (dead)':
            record[SUBSTRATE] = 'dead organism'
        elif record[SUBSTRATE] in concepts:
            saved = concepts[record[SUBSTRATE]]
            record[SUBSTRATE] = saved["scientific_name"]
            if saved["descriptors"]:
                record[SUBSTRATE] += f' ({" ".join(saved["descriptors"])})'


def write_output_file(full_report_records: list, options: Config):
    """
    Writes the formatted records to the output .tsv file.
    """
    output_file_path = options.output_file_path
    output_file_name = options.output_file_name
    with open(os.path.join(output_file_path, output_file_name + '.tsv'), 'w', newline='', encoding='utf-8') as file:
        csv_writer = csv.writer(file, delimiter='\t')
        csv_writer.writerow(HEADERS[:len(HEADERS) - 3])  # all headers except the last 3
        for record in full_report_records:
            csv_writer.writerow(record[:len(HEADERS) - 3])

    print(f'\n{Color.BOLD}Output file saved to:{Color.END} {Color.UNDERLINE}{output_file_path}/{output_file_name}.tsv{Color.END}')
    if options.save_highlight_images:
        print(f'{Color.BOLD}Highlight images saved to:{Color.END} {Color.UNDERLINE}{output_file_path}/highlight-images/{Color.END}')


def write_warnings_file(warning_messages: list, output_file_path: str):
    """
    Writes the warning messages to warnings.tsv in the output folder, without the terminal colors.
    """
    warnings_file_path = os.path.join(output_file_path, 'warnings.tsv')
    with open(warnings_file_path, 'w', newline='', encoding='utf-8') as file:
        csv_writer = csv.writer(file, delimiter='\t')
        csv_writer.writerow(['Sample ID', 'Concept Name', 'UUID', 'Message'])
        for message in warning_messages:
            raw_message = []
            for col in message:
                raw_message.append(col.replace(Color.BOLD, '')
                                   .replace(Color.END, '').replace(Color.YELLOW, '')
                                   .replace(Color.RED, '').replace(Color.UNDERLINE, ''))
            csv_writer.writerow(raw_message)

    print(f'{Color.BOLD}Warnings saved to: {Color.END}{Color.UNDERLINE}{warnings_file_path}{Color.END}')


def offer_to_show_warnings(warning_messages: list):
    """
    Asks whether to print the warning messages in the terminal, and prints them if so.
    """
    print('\nView messages in console?')
    view_messages = input('\nEnter "y" to view, or press enter to skip >> ').lower() in ['y', 'yes']

    if view_messages:
        print(Messages.WARNINGS_HEADER)
        for message in warning_messages:
            if len(message[1]) > 22:
                message[1] = f'{message[1][:22]}...'
            message[2] = message[2][:37]
            print("%-37s%-25s%-40s%-s" % (message[0], message[1], message[2], message[3]))


if __name__ == '__main__':
    main()
