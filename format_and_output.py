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
from typing import Optional

from config import Config, load_config
from util.functions import *
from annotation.annotation_row import AnnotationRow
from annotation.geoform import Geoform
from concept.concept_handler import *
from util.terminal_output import Color, Messages


def main():
    dive_info_headers, dive_info = load_dive_info()
    options = load_config()
    print(f'\n{Color.BOLD}Settings:{Color.END}\n{options}')

    phylogeny_cache_folder = get_phylogeny_cache_folder()
    concepts_file_path = os.path.join(phylogeny_cache_folder, 'concepts.json')
    concepts = load_saved_concepts(phylogeny_cache_folder) if options.load_concepts else {}
    sequence_names = load_sequence_names(options.sequence_names_path)

    # make sure every dive exists in Dives.csv before starting so a missing dive doesn't stop a long run
    dive_rows = match_dives(sequence_names=sequence_names, dive_info=dive_info)

    # created once, so the geoform carries over from one dive to the next
    geoform = Geoform()

    full_report_records = []  # list of every concept formatted for final output
    warning_messages = []  # list of items to review (QA/QC)

    if options.load_concepts:
        print(Messages.DIVE_HEADER)

    for dive_name in sequence_names:
        report_records = process_dive(
            dive_name=dive_name,
            dive_row=dive_rows[dive_name],
            dive_info_headers=dive_info_headers,
            concepts=concepts,
            concepts_file_path=concepts_file_path,
            options=options,
            geoform=geoform,
            warning_messages=warning_messages,
        )
        # Add this formatted dive to the full list of report associate_records
        full_report_records += report_records

    # Save everything to output file
    print('\nSaving output file...')
    save_concepts(concepts=concepts, concepts_file_path=concepts_file_path)

    write_output_file(full_report_records=full_report_records, options=options)
    print(f'\n{Color.YELLOW}There are {len(warning_messages)} warning messages.{Color.END}\n')

    if len(warning_messages) > 0:
        write_warnings_file(warning_messages=warning_messages, output_file_path=options.output_file_path)
        offer_to_show_warnings(warning_messages=warning_messages, show_warnings=options.show_warnings)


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


def save_concepts(concepts: dict, concepts_file_path: str):
    """
    Saves the concepts looked up so far, so the next run can load them instead of looking them up again. Writes to a
    temporary file first, so a run stopped partway through saving can't leave a half-written concepts.json.
    """
    temp_file_path = concepts_file_path + '.tmp'
    with open(temp_file_path, 'w') as file:
        json.dump(concepts, file)
    os.replace(temp_file_path, concepts_file_path)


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
                 concepts_file_path: str,
                 options: Config,
                 geoform: Geoform,
                 warning_messages: list) -> list:
    """
    Fetches a dive's annotations and turns them into output records. Looks up concepts that aren't in `concepts` yet,
    adds them to it, and saves it to `concepts_file_path` after each one.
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

    if has_uch_flag(dive_dict) and get_uch_coordinates(dive_dict) is None:
        warning_messages.append([
            dive_name, 'NA', 'NA',
            f'{Color.RED}UCH_Flag is set but UCH_lat or UCH_long is missing, so no coordinates were output for this '
            f'dive{Color.END} - Add them to {Color.UNDERLINE}Dives.csv{Color.END}'
        ])

    dive_video_timestamps = get_video_time_ranges(media_list=report_json['media'])

    # iterate through all annotations for the dive and fill out the fields required by DSCRTP
    for annotation in report_json['annotations']:
        if annotation.get('group') == 'Challenger 150':
            # this group of annotations won’t be used for any data exports
            continue
        if options.output_type == 'r':  # only output regular annotations
            if annotation.get('group') == 'localization':
                continue  # skip annotations in the 'localization' group
        else:  # only output localizations
            if annotation.get('group') != 'localization':
                continue  # skip annotations not in the 'localization' group
        concept_name = annotation['concept']

        annotation_row = AnnotationRow(
            annotation=annotation,
            reporter=options.reporter,
            reporter_email=options.reporter_email
        )  # object to store all annotation information

        # populate simple data from annotation & Dives.csv
        annotation_row.set_sample_id(dive_name=dive_name)
        annotation_row.set_simple_static_data()
        annotation_row.set_ancillary_data(dive_info=dive_dict, warning_messages=warning_messages)
        annotation_row.set_dive_info(dive_info=dive_dict)

        # get concept info: check WoRMS if specified by user OR if concept info missing from save file
        if concept_name != 'none':
            if concept_name not in concepts:  # if concept name not in saved concepts file, search WoRMS
                if first_round:  # for printing worms header
                    first_round = False
                    print(Messages.WORMS_HEADER)
                concepts[concept_name] = fetch_concept_info(concept_name=concept_name, warning_messages=warning_messages)
                # save now, so a run that stops partway keeps the concepts it already looked up
                save_concepts(concepts=concepts, concepts_file_path=concepts_file_path)

            annotation_row.set_concept_info(concepts=concepts, warning_messages=warning_messages)  # populate annotation row object with concept info

        geoform.update(annotation)

        # populate the rest of the annotation data
        annotation_row.set_media_type(media_type=get_media_type(annotation_row.recorded_time.timestamp, dive_video_timestamps))
        annotation_row.set_id_comments()
        annotation_row.set_indv_count_and_cat_abundance()
        annotation_row.set_size(warning_messages=warning_messages)
        annotation_row.set_condition_comment(warning_messages=warning_messages)
        annotation_row.set_comments_and_sample()
        annotation_row.set_cmecs_geo(cmecs_geo=str(geoform))
        annotation_row.set_habitat(warning_messages=warning_messages)
        annotation_row.set_upon()
        annotation_row.set_id_ref(warning_messages=warning_messages)
        annotation_row.set_image_paths(
            download_highlight_images=options.save_highlight_images,
            output_file_path=os.path.join(options.output_file_path, 'highlight-images'),
            warning_messages=warning_messages,
        )
        annotation_row.set_bounding_box_uuid()

        record = {column: annotation_row.columns[column] for column in HEADERS}  # {column name: value}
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
    return report_records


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
    Looks up a concept in WoRMS and the VARS knowledge base. Stops the run on repeated network failures.
    """
    concept = Concept(concept_name=concept_name)
    try:
        cons_handler = ConceptHandler(concept=concept)
        cons_handler.fetch_worms()
        cons_handler.fetch_vars_synonyms(warning_messages=warning_messages)
    except requests.exceptions.RequestException as error:
        sys.exit(f'\n\n{Color.RED}Stopping: could not look up "{concept_name}" because WoRMS or VARS is not '
                 f'responding, even after several tries.{Color.END}\n{error}\n\nTry again later.')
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
        if record['Substrate'] == 'organism (dead)':
            record['Substrate'] = 'dead organism'
        elif record['Substrate'] in concepts:
            saved = concepts[record['Substrate']]
            record['Substrate'] = saved["scientific_name"]
            if saved["descriptors"]:
                record['Substrate'] += f' ({" ".join(saved["descriptors"])})'


def write_output_file(full_report_records: list, options: Config):
    """
    Writes the formatted records to the output .tsv file.
    """
    output_file_path = options.output_file_path
    output_file_name = options.output_file_name
    with open(os.path.join(output_file_path, output_file_name + '.tsv'), 'w', newline='', encoding='utf-8') as file:
        # the internal columns (INTERNAL_COLUMNS) are left out
        csv_writer = csv.DictWriter(file, fieldnames=OUTPUT_HEADERS, delimiter='\t', extrasaction='ignore')
        csv_writer.writeheader()
        csv_writer.writerows(full_report_records)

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


def offer_to_show_warnings(warning_messages: list, show_warnings: Optional[bool]):
    """
    Prints the warning messages in the terminal if show_warnings is True, asking first if it is None.
    """
    if show_warnings is None:
        print('\nView messages in console?')
        show_warnings = input('\nEnter "y" to view, or press enter to skip >> ').lower() in ['y', 'yes']

    if show_warnings:
        print(Messages.WARNINGS_HEADER)
        for message in warning_messages:
            if len(message[1]) > 22:
                message[1] = f'{message[1][:22]}...'
            message[2] = message[2][:37]
            print("%-37s%-25s%-40s%-s" % (message[0], message[1], message[2], message[3]))


if __name__ == '__main__':
    main()
