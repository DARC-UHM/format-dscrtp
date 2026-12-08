import os
import sys
from unittest.mock import patch

import pytest
import requests

import format_and_output


class TestFetchConceptInfo:

    @patch('util.network.get', side_effect=requests.exceptions.RetryError('too many 503 error responses'))
    def test_stops_when_worms_keeps_failing(self, mock_get):
        with pytest.raises(SystemExit) as stop:
            format_and_output.fetch_concept_info(concept_name='Myctophidae', warning_messages=[])
        assert 'Myctophidae' in str(stop.value.code)

    @patch('util.network.get', side_effect=requests.exceptions.ConnectionError('Remote end closed connection'))
    def test_stops_when_connection_keeps_dropping(self, mock_get):
        with pytest.raises(SystemExit):
            format_and_output.fetch_concept_info(concept_name='Actinopterygii', warning_messages=[])


class TestPhylogenyCacheFolder:

    @staticmethod
    def use_platform(monkeypatch, os_name: str, platform: str, home: str):
        """ Makes the script think it is running on the given platform, with the given home folder. """
        monkeypatch.setenv('HOME', home)
        monkeypatch.setenv('USERPROFILE', home)  # where os.path.expanduser looks on Windows
        monkeypatch.setattr(os, 'name', os_name)
        monkeypatch.setattr(sys, 'platform', platform)

    def test_windows(self, tmp_path, monkeypatch):
        monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'AppData' / 'Local'))
        self.use_platform(monkeypatch, 'nt', 'win32', str(tmp_path))
        assert format_and_output.get_phylogeny_cache_folder() == \
            os.path.join(str(tmp_path / 'AppData' / 'Local'), 'CTDProcess')

    def test_mac(self, tmp_path, monkeypatch):
        self.use_platform(monkeypatch, 'posix', 'darwin', str(tmp_path))
        assert format_and_output.get_phylogeny_cache_folder() == \
            os.path.join(str(tmp_path), 'Library/Application Support', 'CTDProcess')

    def test_linux(self, tmp_path, monkeypatch):
        monkeypatch.delenv('XDG_CACHE_HOME', raising=False)
        self.use_platform(monkeypatch, 'posix', 'linux', str(tmp_path))
        assert format_and_output.get_phylogeny_cache_folder() == os.path.join(str(tmp_path), '.cache', 'CTDProcess')

    def test_linux_xdg_cache_home(self, tmp_path, monkeypatch):
        monkeypatch.setenv('XDG_CACHE_HOME', str(tmp_path / 'my-cache'))
        self.use_platform(monkeypatch, 'posix', 'linux', str(tmp_path))
        assert format_and_output.get_phylogeny_cache_folder() == os.path.join(str(tmp_path / 'my-cache'), 'CTDProcess')

    def test_linux_relative_xdg_cache_home_is_ignored(self, tmp_path, monkeypatch):
        monkeypatch.setenv('XDG_CACHE_HOME', 'relative/cache')
        self.use_platform(monkeypatch, 'posix', 'linux', str(tmp_path))
        assert format_and_output.get_phylogeny_cache_folder() == os.path.join(str(tmp_path), '.cache', 'CTDProcess')

    def test_creates_missing_folders(self, tmp_path, monkeypatch):
        # e.g. a new Linux account with no ~/.cache yet
        monkeypatch.delenv('XDG_CACHE_HOME', raising=False)
        self.use_platform(monkeypatch, 'posix', 'linux', str(tmp_path / 'new-home'))
        cache_folder = format_and_output.get_phylogeny_cache_folder()
        assert cache_folder == os.path.join(str(tmp_path / 'new-home'), '.cache', 'CTDProcess')
        assert os.path.isdir(cache_folder)
