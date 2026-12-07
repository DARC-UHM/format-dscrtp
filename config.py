"""
The options for a run of format_and_output.py. Any option set in config.ini (next to this file) is used as is, and
anything config.ini leaves blank is asked for when the script runs. See config.example.ini for the settings.
"""

import configparser
import os
import sys
from dataclasses import dataclass
from typing import Optional

from util.terminal_output import Messages

CONFIG_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.ini')

# the settings config.ini can hold, by section
SETTINGS = {
    'run': ['output_file_name', 'output_folder', 'sequence_names_file', 'save_highlight_images', 'annotation_type',
            'load_saved_concepts', 'show_warnings'],
    'reporter': ['name', 'email'],
}


@dataclass
class Config:
    """ The choices for a run. """
    output_file_name: str
    output_file_path: str
    sequence_names_path: str
    save_highlight_images: bool
    output_type: str  # 'r' for regular annotations, 'l' for localizations
    load_concepts: bool
    reporter: str
    reporter_email: str
    show_warnings: Optional[bool] = None  # whether to print the warnings at the end (None: ask then)

    def __str__(self) -> str:
        config_vals = {
            'Output file name:': self.output_file_name,
            'Output folder:': self.output_file_path,
            'Sequence names file:': self.sequence_names_path,
            'Save highlight images:': format_yes_no(self.save_highlight_images),
            'Annotation type:': 'regular' if self.output_type == 'r' else 'localization',
            'Load saved concepts:': format_yes_no(self.load_concepts),
            'Show warnings:': '(ask at the end)' if self.show_warnings is None else format_yes_no(self.show_warnings),
            'Reporter name:': self.reporter,
            'Reporter email:': self.reporter_email,
        }
        width = max(len(setting) for setting in config_vals)
        lines = []
        for key, value in config_vals.items():
            lines += [f'{key:<{width}} {value}']
        return '\n'.join(lines)


def load_config(config_file_path: Optional[str] = None) -> Config:
    """
    Gets the options for this run from config.ini, asking for any that it leaves blank.
    """
    config_file_path = config_file_path or CONFIG_FILE_PATH
    settings = read_config_file(config_file_path)

    # check the values in config.ini before asking anything, so a mistake there shows up straight away
    save_highlight_images = parse_yes_no(settings, config_file_path, 'save_highlight_images')
    output_type = parse_annotation_type(settings, config_file_path)
    load_concepts = parse_yes_no(settings, config_file_path, 'load_saved_concepts')
    show_warnings = parse_yes_no(settings, config_file_path, 'show_warnings')

    output_file_name = settings.get('output_file_name') or input('Name of output file (without the .tsv file extension: ')
    # Paths are made absolute here, so relative paths and '~' are read from the folder the script was started in
    output_file_path = settings.get('output_folder') or input('Path to folder of output files: ').strip()
    output_file_path = os.path.abspath(os.path.expanduser(output_file_path))
    sequence_names_path = settings.get('sequence_names_file') or input('Path to a list of sequence names: ').strip()
    sequence_names_path = os.path.abspath(os.path.expanduser(sequence_names_path))
    if save_highlight_images is None:
        save_highlight_images = input('Download highlight images? (y/n): ').lower() in ['y', 'yes']

    # Decide whether to output only localizations or only regular annotations
    while output_type not in ['r', 'l']:
        output_type = input('Output regular annotations or localizations? '
                            '(enter "r" for regular or "l" for localizations): ').strip().lower()

    reporter = settings.get('name') or input('Reporter name (Last, First): ').strip()
    reporter_email = settings.get('email') or input('Reporter email: ').strip()

    # Decide whether to load or overwrite concepts
    if load_concepts is None:
        load_concepts = input(Messages.LOAD_CONCEPTS_PROMPT).lower() in ['y', 'yes']

    return Config(
        output_file_name=output_file_name,
        output_file_path=output_file_path,
        sequence_names_path=sequence_names_path,
        save_highlight_images=save_highlight_images,
        output_type=output_type,
        load_concepts=load_concepts,
        reporter=reporter,
        reporter_email=reporter_email,
        show_warnings=show_warnings,
    )


def read_config_file(config_file_path: str) -> dict:
    """
    Reads the settings that config.ini fills in, as {setting: value}. Returns an empty dict if there is no config.ini.
    """
    if not os.path.exists(config_file_path):
        return {}
    parser = configparser.ConfigParser(interpolation=None)  # no interpolation, so a '%' in a path is just a '%'
    try:
        parser.read(config_file_path, encoding='utf-8')
    except configparser.Error as err:
        config_error(config_file_path, str(err))

    settings = {}
    for section in parser.sections():
        if section not in SETTINGS:
            expected = ', '.join(f'[{name}]' for name in SETTINGS)
            config_error(config_file_path, f'unknown section [{section}] (the sections are {expected})')
        for setting, value in parser.items(section):
            if setting not in SETTINGS[section]:
                expected = ', '.join(SETTINGS[section])
                config_error(config_file_path, f'unknown setting "{setting}" in [{section}] (the settings are {expected})')
            if value.strip():
                settings[setting] = value.strip()
    return settings


def parse_yes_no(settings: dict, config_file_path: str, setting: str) -> Optional[bool]:
    """
    Reads a yes/no setting. Returns None if config.ini leaves it blank.
    """
    value = settings.get(setting)
    if value is None:
        return None
    if value.lower() in ['y', 'yes', 'true']:
        return True
    if value.lower() in ['n', 'no', 'false']:
        return False
    config_error(config_file_path, f'{setting} must be yes or no (it is "{value}")')


def parse_annotation_type(settings: dict, config_file_path: str) -> Optional[str]:
    """
    Reads the annotation_type setting, 'regular' or 'localization', as the output_type used in the script: 'r' for
    regular annotations or 'l' for localizations. Returns None if blank.
    """
    value = settings.get('annotation_type')
    if value is None:
        return None
    output_types = {'regular': 'r', 'localization': 'l'}
    if value.lower() not in output_types:
        config_error(config_file_path, f'annotation_type must be regular or localization (it is "{value}")')
    return output_types[value.lower()]


def format_yes_no(value: bool) -> str:
    return 'yes' if value else 'no'


def config_error(config_file_path: str, message: str):
    """
    Stops the script with a message about a problem in config.ini.
    """
    sys.exit(f'Problem in {config_file_path}: {message}')
