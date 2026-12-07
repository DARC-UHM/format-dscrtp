import configparser
import os
import re

import pytest

from config import Config, SETTINGS, load_config, read_config_file

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLE_PATH = os.path.join(REPO_ROOT, 'config.example.ini')


def answer_prompts(monkeypatch, answers: list) -> list:
    """ Answers the script's questions in order, and returns the list of questions it asked. """
    asked = []
    answers = iter(answers)

    def fake_input(prompt=''):
        asked.append(prompt)
        return next(answers)

    monkeypatch.setattr('builtins.input', fake_input)
    return asked


def write_config(path, text: str) -> str:
    with open(path, 'w', encoding='utf-8') as file:
        file.write(text)
    return str(path)


class TestLoadConfig:

    def test_no_config_file_asks_everything(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        asked = answer_prompts(monkeypatch, ['NA134', 'out', 'seqs.csv', 'y', 'l', 'Doe, Jane', 'jane@example.com', 'n'])
        options = load_config(str(tmp_path / 'config.ini'))
        assert len(asked) == 8
        assert options == Config(
            output_file_name='NA134',
            output_file_path=str(tmp_path / 'out'),
            sequence_names_path=str(tmp_path / 'seqs.csv'),
            save_highlight_images=True,
            output_type='l',
            load_concepts=False,
            reporter='Doe, Jane',
            reporter_email='jane@example.com',
            show_warnings=None,  # asked at the end of the run
        )

    def test_full_config_file_asks_nothing(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv('HOME', str(tmp_path / 'home'))
        asked = answer_prompts(monkeypatch, [])
        options = load_config(write_config(tmp_path / 'config.ini', (
            '[run]\n'
            'output_file_name = NA134\n'
            'output_folder = ~/out\n'
            'sequence_names_file = lists/seqs.csv\n'
            'save_highlight_images = Yes\n'
            'annotation_type = Localization\n'
            'load_saved_concepts = no\n'
            'show_warnings = yes\n'
            '[reporter]\n'
            'name = Doe, Jane\n'
            'email = jane@example.com\n'
        )))
        assert asked == []
        assert options == Config(
            output_file_name='NA134',
            output_file_path=os.path.join(str(tmp_path / 'home'), 'out'),
            sequence_names_path=str(tmp_path / 'lists' / 'seqs.csv'),
            save_highlight_images=True,
            output_type='l',
            load_concepts=False,
            reporter='Doe, Jane',
            reporter_email='jane@example.com',
            show_warnings=True,
        )

    def test_only_blank_settings_are_asked(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        asked = answer_prompts(monkeypatch, ['NA134', 'seqs.csv', 'n', 'r', 'y'])
        options = load_config(write_config(tmp_path / 'config.ini', (
            '[run]\n'
            'output_file_name =\n'
            'output_folder = /data/out\n'
            '[reporter]\n'
            'name = Doe, Jane\n'
            'email = jane@example.com\n'
        )))
        assert len(asked) == 5
        assert not any('Reporter' in prompt for prompt in asked)
        assert options.output_file_name == 'NA134'
        assert options.output_file_path == os.path.abspath('/data/out')
        assert options.reporter == 'Doe, Jane'

    def test_percent_sign_in_a_path(self, tmp_path, monkeypatch):
        answer_prompts(monkeypatch, ['NA134', 'seqs.csv', 'n', 'r', 'y', 'Doe, Jane', 'jane@example.com'])
        options = load_config(write_config(tmp_path / 'config.ini', '[run]\noutput_folder = /data/100%\n'))
        assert options.output_file_path == os.path.abspath('/data/100%')

    @pytest.mark.parametrize('text, message', [
        ('[run]\nsave_highlight_images = maybe\n', 'save_highlight_images must be yes or no'),
        ('[run]\nload_saved_concepts = 2\n', 'load_saved_concepts must be yes or no'),
        ('[run]\nannotation_type = r\n', 'annotation_type must be regular or localization'),
        ('[run]\nannotation_type = annotation\n', 'annotation_type must be regular or localization'),
        ('[run]\noutput_foler = /data/out\n', 'unknown setting "output_foler" in [run]'),
        ('[paths]\noutput_folder = /data/out\n', 'unknown section [paths]'),
        ('output_folder = /data/out\n', 'File contains no section headers'),
    ])
    def test_mistakes_stop_before_any_question(self, tmp_path, monkeypatch, text, message):
        asked = answer_prompts(monkeypatch, [])
        with pytest.raises(SystemExit, match=message.replace('[', r'\[')):
            load_config(write_config(tmp_path / 'config.ini', text))
        assert asked == []


class TestExampleConfig:

    def test_example_has_every_setting_and_sets_nothing(self):
        parser = configparser.ConfigParser(interpolation=None)
        parser.read(EXAMPLE_PATH, encoding='utf-8')
        assert {section: list(parser[section]) for section in parser.sections()} == SETTINGS
        assert read_config_file(EXAMPLE_PATH) == {}

    def test_examples_are_valid(self, tmp_path, monkeypatch):
        # fill in every setting with its example, as someone copying them would: the script should accept them all
        with open(EXAMPLE_PATH, encoding='utf-8') as file:
            text = file.read()
        examples = re.findall(r'^# Example:\n# (\w+) = (.+)\n\1 =$', text, re.MULTILINE)
        assert sorted(setting for setting, _ in examples) == sorted(sum(SETTINGS.values(), []))
        for setting, value in examples:
            text = re.sub(rf'^{setting} =$', f'{setting} = {value}', text, flags=re.MULTILINE)
        asked = answer_prompts(monkeypatch, [])
        options = load_config(write_config(tmp_path / 'config.ini', text))
        assert asked == []
        assert options.output_file_name == 'NA134'
        assert options.output_file_path == '/Users/darc/Desktop/AnnotationExtracts'
        assert options.output_type == 'r'
        assert options.reporter == 'Doe, Jane'


class TestShowConfig:

    def test_shows_every_setting_like_config_ini(self):
        options = Config(
            output_file_name='NA134',
            output_file_path='/data/out',
            sequence_names_path='/data/seqs.csv',
            save_highlight_images=False,
            output_type='l',
            load_concepts=True,
            reporter='Doe, Jane',
            reporter_email='jane@example.com',
            show_warnings=None,
        )
        assert str(options) == (
            'Output file name:      NA134\n'
            'Output folder:         /data/out\n'
            'Sequence names file:   /data/seqs.csv\n'
            'Save highlight images: no\n'
            'Annotation type:       localization\n'
            'Load saved concepts:   yes\n'
            'Show warnings:         (ask at the end)\n'
            'Reporter name:         Doe, Jane\n'
            'Reporter email:        jane@example.com'
        )
