"""
Runs format_and_output.main() from start to finish and compares its output files with the expected ones in
test/full_run/. The HURLSTOR response is faked from the sample annotations, the concepts come from a saved concepts file
(so WoRMS is never queried), and the script runs in a temporary folder with its own Dives.csv, cache folder and
config.ini.

After an intentional change to the output, update the expected files with:
    UPDATE_EXPECTED=1 pytest test/test_full_run.py
"""

import copy
import csv
import json
import os
import sys
from types import SimpleNamespace

import pytest
import requests

import config
import format_and_output
from test.data_for_tests import annotations, concepts, dive_dict
from util.constants import NULL_VAL_INT, NULL_VAL_STRING, UCH_LOCATION_MESSAGE

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPECTED_FOLDER = os.path.join(REPO_ROOT, 'test', 'full_run')
DIVE_NAME = dive_dict['DIVENUMBER']
DIVE_URL = f'http://hurlstor.soest.hawaii.edu:8086/query/dive/{DIVE_NAME.replace(" ", "%20")}'
# the reporter in the expected output
REPORTER_NAME = 'Bingo, Sarah'
REPORTER_EMAIL = 'sarahr6@hawaii.edu'


class FakeDiveResponse:
    """ The HURLSTOR response for DIVE_NAME, built from the sample annotations. """
    status_code = 200

    def __init__(self):
        dive_annotations = copy.deepcopy(annotations)
        for annotation in dive_annotations:
            annotation.setdefault('image_references', [])  # HURLSTOR always includes this, the sample data doesn't
        # one long video covering some of the annotations, so both 'video observation' and 'still image' are output
        media = [{'video_name': 'test video', 'start_timestamp': '2014-09-05T14:00:00Z', 'duration_millis': 7200000}]
        self._json = {'annotations': dive_annotations, 'media': media}

    def json(self):
        return self._json

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeImageResponse:
    """ A highlight image download. """
    status_code = 200
    content = b'fake image'


def placeholder_concept(concept_name: str) -> dict:
    """ A saved-concept entry for sample concepts that aren't in the concepts fixture. """
    return {
        'scientific_name': concept_name, 'aphia_id': NULL_VAL_INT, 'authorship': NULL_VAL_STRING, 'synonyms': [],
        'taxon_rank': NULL_VAL_STRING, 'taxon_ranks': {}, 'descriptors': [], 'vernacular_name': NULL_VAL_STRING,
    }


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    """
    A temporary folder to run the script in, with reference/Dives.csv, a saved concepts file, a config.ini that only
    sets the reporter, and fake HTTP.
    """
    os.makedirs(tmp_path / 'reference')
    write_dives_csv(tmp_path)

    # point the cache location of every platform into the temporary folder, then save the concepts where the script
    # will look for them
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'home' / 'AppData' / 'Local'))
    monkeypatch.setenv('XDG_CACHE_HOME', str(tmp_path / 'home' / '.cache'))
    cache_folder = format_and_output.get_phylogeny_cache_folder()
    saved_concepts = dict(concepts)
    for annotation in annotations:
        if annotation['concept'] not in saved_concepts:
            saved_concepts[annotation['concept']] = placeholder_concept(annotation['concept'])
    with open(os.path.join(cache_folder, 'concepts.json'), 'w') as file:
        json.dump(saved_concepts, file)

    requested_urls = []

    def fake_get(url, *args, **kwargs):
        requested_urls.append(url)
        if url.startswith('https://hurlimage.soest.hawaii.edu/'):
            return FakeImageResponse()
        assert url == DIVE_URL, f'unexpected request: {url}'
        return FakeDiveResponse()

    monkeypatch.setattr(requests, 'get', fake_get)
    write_config(tmp_path / 'config.ini')
    monkeypatch.setattr(config, 'CONFIG_FILE_PATH', str(tmp_path / 'config.ini'))
    monkeypatch.chdir(tmp_path)
    os.makedirs(tmp_path / 'output')
    return SimpleNamespace(folder=tmp_path, output_folder=tmp_path / 'output', config_path=tmp_path / 'config.ini',
                           requested_urls=requested_urls)


def write_dives_csv(folder, extra_columns: dict = None):
    """ Writes reference/Dives.csv with the sample dive, plus any extra columns given. """
    dive_row = {**dive_dict, **(extra_columns or {})}
    with open(folder / 'reference' / 'Dives.csv', 'w', newline='', encoding='utf-8') as file:
        writer = csv.writer(file)
        writer.writerow(dive_row.keys())
        writer.writerow(dive_row.values())


def write_sequence_names(path, dive_names: list):
    with open(path, 'w', newline='', encoding='utf-8') as file:
        writer = csv.writer(file)
        writer.writerow(['OID', 'Dive_Sequence_Number'])
        for i, dive_name in enumerate(dive_names, start=1):
            writer.writerow([i, dive_name])


def write_config(path, run_settings: dict = None):
    """ Writes a config.ini with the reporter from the expected output, plus any [run] settings given. """
    lines = ['[run]'] + [f'{setting} = {value}' for setting, value in (run_settings or {}).items()]
    lines += ['', '[reporter]', f'name = {REPORTER_NAME}', f'email = {REPORTER_EMAIL}', '']
    with open(path, 'w', encoding='utf-8') as file:
        file.write('\n'.join(lines))


def run_script(monkeypatch, answers: list):
    """ Runs the script, answering its prompts in order. """
    answers = iter(answers)
    monkeypatch.setattr('builtins.input', lambda prompt='': next(answers))
    format_and_output.main()


def read_tsv(path) -> list:
    """ Reads a .tsv file, replacing the 'Modified' column (today's date) so the output can be compared. """
    with open(path, newline='', encoding='utf-8') as file:
        rows = list(csv.reader(file, delimiter='\t'))
    if 'Modified' in rows[0]:
        modified = rows[0].index('Modified')
        for row in rows[1:]:
            row[modified] = 'TODAY'
    return rows


def assert_matches_expected(actual_path, expected_name: str):
    actual = read_tsv(actual_path)
    expected_path = os.path.join(EXPECTED_FOLDER, expected_name)
    if os.environ.get('UPDATE_EXPECTED'):
        with open(expected_path, 'w', newline='', encoding='utf-8') as file:
            csv.writer(file, delimiter='\t').writerows(actual)
    assert actual == read_tsv(expected_path)


def test_full_run(workspace, monkeypatch):
    write_sequence_names(workspace.folder / 'sequences.csv', [DIVE_NAME])
    run_script(monkeypatch, [
        'full_run',                    # output file name
        str(workspace.output_folder),  # output folder
        'sequences.csv',               # sequence list (relative to the folder the script runs in)
        'n',                           # download highlight images?
        'r',                           # regular annotations or localizations?
        'y',                           # load saved concepts?
        '',                            # view warnings in the console?
    ])
    assert workspace.requested_urls == [DIVE_URL]
    assert sorted(os.listdir(workspace.output_folder)) == ['full_run.tsv', 'warnings.tsv']
    assert_matches_expected(workspace.output_folder / 'full_run.tsv', 'expected_output.tsv')
    assert_matches_expected(workspace.output_folder / 'warnings.tsv', 'expected_warnings.tsv')


def test_full_run_from_config(workspace, monkeypatch, capsys):
    # every setting is in config.ini, so the script shouldn't ask anything
    write_sequence_names(workspace.folder / 'sequences.csv', [DIVE_NAME])
    write_config(workspace.config_path, {
        'output_file_name': 'full_run',
        'output_folder': 'output',
        'sequence_names_file': 'sequences.csv',
        'save_highlight_images': 'no',
        'annotation_type': 'regular',
        'load_saved_concepts': 'yes',
        'show_warnings': 'no',
    })
    run_script(monkeypatch, [])  # no answers to give
    # the settings are shown before the run starts, with the folders as full paths
    printed = capsys.readouterr().out
    assert f'Output folder:' in printed
    assert str(workspace.output_folder) in printed
    assert sorted(os.listdir(workspace.output_folder)) == ['full_run.tsv', 'warnings.tsv']
    assert_matches_expected(workspace.output_folder / 'full_run.tsv', 'expected_output.tsv')
    assert_matches_expected(workspace.output_folder / 'warnings.tsv', 'expected_warnings.tsv')


def test_full_run_highlight_images(workspace, monkeypatch):
    write_sequence_names(workspace.folder / 'sequences.csv', [DIVE_NAME])
    run_script(monkeypatch, ['full_run', str(workspace.output_folder), 'sequences.csv', 'y', 'r', 'y', ''])
    image_urls = [url for url in workspace.requested_urls if url != DIVE_URL]
    assert image_urls  # the sample annotations include one highlight image
    image_folder = workspace.output_folder / 'highlight-images'
    assert sorted(os.listdir(image_folder)) == sorted(url.split('/')[-1] for url in image_urls)
    assert (image_folder / image_urls[0].split('/')[-1]).read_bytes() == b'fake image'
    assert os.getcwd() == str(workspace.folder)  # the script shouldn't change the working folder
    assert_matches_expected(workspace.output_folder / 'full_run.tsv', 'expected_output.tsv')
    assert_matches_expected(workspace.output_folder / 'warnings.tsv', 'expected_warnings.tsv')


def output_coordinates(path) -> set:
    """ The (Latitude, Longitude) pairs in an output file. """
    rows = read_tsv(path)
    latitude, longitude = rows[0].index('Latitude'), rows[0].index('Longitude')
    return {(row[latitude], row[longitude]) for row in rows[1:]}


def test_full_run_uch_dive(workspace, monkeypatch):
    # a dive in a sensitive area: no record may show its exact coordinates
    write_dives_csv(workspace.folder, {'UCH_Flag': 'Y', 'UCH_lat': '21.3', 'UCH_long': '-157.8'})
    write_sequence_names(workspace.folder / 'sequences.csv', [DIVE_NAME])
    run_script(monkeypatch, ['full_run', str(workspace.output_folder), 'sequences.csv', 'n', 'r', 'y', ''])
    # records with no ancillary data at all have no coordinates (-999), as in any dive
    assert output_coordinates(workspace.output_folder / 'full_run.tsv') == {('21.3', '-157.8'), ('-999', '-999')}
    # the records given the dive's coordinates say why; the ones with no ancillary data don't
    rows = read_tsv(workspace.output_folder / 'full_run.tsv')
    latitude, comments = rows[0].index('Latitude'), rows[0].index('LocationComments')
    assert {(row[latitude], row[comments]) for row in rows[1:]} == {
        ('21.3', UCH_LOCATION_MESSAGE), ('-999', NULL_VAL_STRING)
    }
    assert 'UCH_Flag' not in (workspace.output_folder / 'warnings.tsv').read_text(encoding='utf-8')


def test_full_run_uch_dive_missing_coordinates(workspace, monkeypatch):
    # flagged, but UCH_long is blank: no coordinates at all, and one warning for the dive
    write_dives_csv(workspace.folder, {'UCH_Flag': 'Y', 'UCH_lat': '21.3', 'UCH_long': ''})
    write_sequence_names(workspace.folder / 'sequences.csv', [DIVE_NAME])
    run_script(monkeypatch, ['full_run', str(workspace.output_folder), 'sequences.csv', 'n', 'r', 'y', ''])
    assert output_coordinates(workspace.output_folder / 'full_run.tsv') == {('-999', '-999')}
    warnings = read_tsv(workspace.output_folder / 'warnings.tsv')
    uch_warnings = [row for row in warnings if 'UCH_Flag is set' in row[3]]
    assert len(uch_warnings) == 1
    assert uch_warnings[0][0] == DIVE_NAME


def test_full_run_saves_concepts_as_it_goes(workspace, monkeypatch):
    # WoRMS stops responding on the third concept: the two looked up before it should already be saved
    looked_up = []

    def fake_fetch_concept_info(concept_name, warning_messages):
        if len(looked_up) == 2:
            sys.exit('WoRMS is not responding')
        looked_up.append(concept_name)
        return placeholder_concept(concept_name)

    monkeypatch.setattr(format_and_output, 'fetch_concept_info', fake_fetch_concept_info)
    write_sequence_names(workspace.folder / 'sequences.csv', [DIVE_NAME])
    with pytest.raises(SystemExit):
        run_script(monkeypatch, [
            'full_run',                    # output file name
            str(workspace.output_folder),  # output folder
            'sequences.csv',               # sequence list
            'n',                           # download highlight images?
            'r',                           # regular annotations or localizations?
            'n',                           # load saved concepts? no, so every concept is looked up
        ])
    concepts_file_path = os.path.join(format_and_output.get_phylogeny_cache_folder(), 'concepts.json')
    with open(concepts_file_path) as file:
        assert json.load(file) == {concept_name: placeholder_concept(concept_name) for concept_name in looked_up}
    assert not os.path.exists(concepts_file_path + '.tmp')


def test_full_run_missing_dive(workspace, monkeypatch):
    write_sequence_names(workspace.folder / 'sequences.csv', [DIVE_NAME, 'Nonexistent 123'])
    with pytest.raises(SystemExit) as exit_info:
        run_script(monkeypatch, ['missing_dive', str(workspace.output_folder), 'sequences.csv', 'n', 'r', 'y'])
    assert exit_info.value.code == 1
    assert workspace.requested_urls == []
    assert os.listdir(workspace.output_folder) == []
