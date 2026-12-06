from dataclasses import dataclass
from typing import Optional

from util.constants import NULL_VAL_STRING
from util.functions import get_association


@dataclass
class Geoform:
    """
    The current CMECS megahabitat and habitat, for the CMECSGeoForm column. Annotators only record these when they
    change, so each annotation uses the most recent values.
    """
    megahabitat: str = NULL_VAL_STRING
    habitat: Optional[str] = None

    def update(self, annotation: dict):
        """
        Updates the megahabitat and habitat if the annotation records a new one. A new megahabitat clears the habitat.
        """
        megahabitat = get_association(annotation, 'megahabitat')
        if megahabitat:
            self.megahabitat = megahabitat['to_concept']
            self.habitat = None
        habitat = get_association(annotation, 'habitat')
        if habitat:
            self.habitat = habitat['to_concept']

    def __str__(self) -> str:
        """
        The CMECSGeoForm value: 'megahabitat, habitat', or just the megahabitat if there is no habitat.
        """
        if self.habitat is None:
            return self.megahabitat
        return f'{self.megahabitat}, {self.habitat}'
