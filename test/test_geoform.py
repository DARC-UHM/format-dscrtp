from annotation.geoform import Geoform


def annotation_with(**associations) -> dict:
    """ An annotation with the given associations, e.g. annotation_with(habitat='canyon'). """
    return {'associations': [
        {'link_name': link_name, 'to_concept': to_concept, 'link_value': 'nil'}
        for link_name, to_concept in associations.items()
    ]}


class TestGeoform:

    def test_starts_as_na(self):
        assert str(Geoform()) == 'NA'

    def test_carries_over_and_updates(self):
        geoform = Geoform()
        steps = [
            (annotation_with(megahabitat='continental shelf'), 'continental shelf'),
            (annotation_with(habitat='canyon'), 'continental shelf, canyon'),
            (annotation_with(), 'continental shelf, canyon'),  # nothing recorded: carries over
            (annotation_with(habitat='ridge'), 'continental shelf, ridge'),
            (annotation_with(megahabitat='continental slope'), 'continental slope'),  # clears the habitat
        ]
        for annotation, expected in steps:
            geoform.update(annotation)
            assert str(geoform) == expected

    def test_megahabitat_and_habitat_on_one_annotation(self):
        geoform = Geoform()
        geoform.update(annotation_with(megahabitat='continental shelf', habitat='canyon'))
        assert str(geoform) == 'continental shelf, canyon'

    def test_habitat_before_any_megahabitat(self):
        geoform = Geoform()
        geoform.update(annotation_with(habitat='canyon'))
        assert str(geoform) == 'NA, canyon'

    def test_megahabitat_with_a_comma(self):
        geoform = Geoform()
        geoform.update(annotation_with(megahabitat='shelf, outer'))
        geoform.update(annotation_with(habitat='canyon'))
        assert str(geoform) == 'shelf, outer, canyon'
