"""
Deletes the saved concepts file (concepts.json), so the next run looks every concept up in WoRMS again. Other files in
the cache folder are left alone.

Usage:
    python3 clear_concepts_cache.py
"""

import os

from format_and_output import get_phylogeny_cache_folder


def clear_concepts_cache(phylogeny_cache_folder: str) -> bool:
    """
    Deletes concepts.json from the cache folder. Returns whether there was one to delete.
    """
    concepts_file_path = os.path.join(phylogeny_cache_folder, 'concepts.json')
    if not os.path.exists(concepts_file_path):
        return False
    os.remove(concepts_file_path)
    return True


if __name__ == '__main__':
    if clear_concepts_cache(get_phylogeny_cache_folder()):
        print('Saved concepts cleared. The next run will look every concept up in WoRMS.')
    else:
        print('No saved concepts to clear.')
