import os

from clear_concepts_cache import clear_concepts_cache


def test_deletes_saved_concepts(tmp_path):
    (tmp_path / 'concepts.json').write_text('{}')
    (tmp_path / 'ctd_process_config.json').write_text('{}')  # another tool's file in the same folder
    assert clear_concepts_cache(str(tmp_path)) is True
    assert os.listdir(tmp_path) == ['ctd_process_config.json']


def test_nothing_to_clear(tmp_path):
    assert clear_concepts_cache(str(tmp_path)) is False
