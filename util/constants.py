"""
This file holds basic data that is not changed each time format_and_output.py is run.
"""

# DSCRTP accepted null vals
NULL_VAL_INT = -999
NULL_VAL_STRING = 'NA'

# every column of a record, in output order (the INTERNAL_COLUMNS are left out of the output file)
HEADERS = [
    'SampleID',
    'TrackingID',
    'Citation',
    'Repository',
    'ScientificName',
    'VernacularNameCategory',
    'VernacularName',
    'TaxonRank',
    'AphiaID',
    'LifeScienceIdentifier',
    'Phylum',
    'Class',
    'Subclass',
    'Order',
    'Suborder',
    'Family',
    'Subfamily',
    'Genus',
    'Subgenus',
    'Species',
    'Subspecies',
    'ScientificNameAuthorship',
    'Morphospecies',
    'CombinedNameID',
    'Synonyms',
    'IdentificationComments',
    'IdentifiedBy',
    'IdentificationDate',
    'IdentificationQualifier',
    'IdentificationVerificationStatus',
    'Ocean',
    'LargeMarineEcosystem',
    'Country',
    'FishCouncilRegion',
    'Locality',
    'Latitude',
    'Longitude',
    'DepthInMeters',
    'DepthMethod',
    'MinimumDepthInMeters',
    'MaximumDepthInMeters',
    'LocationComments',
    'ObservationDate',
    'ObservationTime',
    'SurveyID',
    'Vessel',
    'PI',
    'PIAffiliation',
    'Purpose',
    'SurveyComments',
    'Station',
    'EventID',
    'SamplingEquipment',
    'VehicleName',
    'SampleAreaInSquareMeters',  # hardcoded for now, keeping column in case of future update (at request of DARC)
    'footprintWKT',  # same ^
    'footprintSRS',  # same ^
    'IndividualCount',
    'CategoricalAbundance',
    'Density',
    'Cover',
    'VerbatimSize',
    'MinimumSize',
    'MaximumSize',
    'WeightInKg',
    'Condition',
    'AssociatedTaxa',
    'OccurrenceComments',
    'LocationAccuracy',
    'NavType',
    'OtherData',
    'Habitat',
    'Substrate',
    'CMECSGeoForm',
    'Temperature',
    'Salinity',
    'Oxygen',
    'RecordType',
    'ImageFilePath',
    'HighlightImageFilePath',
    'DataProvider',
    'DataContact',
    'Modified',
    'WebSite',
    'EntryDate',
    'Reporter',
    'ReporterEmail',
    'ReporterComments',
    'BoundingBoxID',
    'IdentityReference',  # internal
    'UponIsCreature',  # internal
    'VARSConceptName',  # internal
]

# columns used while processing records that are not written to the output file
INTERNAL_COLUMNS = ['IdentityReference', 'UponIsCreature', 'VARSConceptName']

# the columns of the output file, in order
OUTPUT_HEADERS = [column for column in HEADERS if column not in INTERNAL_COLUMNS]

# Substrate code translations and grain size order
SUB_CONCEPTS = {
    'sed': 'sediment',
    'peb': 'pebble',
    'cob': 'cobble',
    'bou': 'boulder',
    'bed': 'bedrock',
    'chi': 'chimney',
    'man': 'man-made',
    'dead': 'dead',
    'dik': 'dike rock formation of',
    'c': 'cemented',
    'b': 'basalt',
    'l': 'limestone',
    'fl': 'fluted',
    'blk': 'block',
    'nodmn': 'manganese nodules',
    'orgcn': 'Cnidaria',
    'orgal': 'algal organism',
    'orgrho': 'Rhodophyta',
    'rov': 'remotely operated underwater vehicle',
    'ven': 'vent',
    'mn': 'with manganese crust',
    'pi': ['pillow lava formation of', 'from pillow lava'],
    'a': 'composed of algal carbonate',
    't': 'talus',
    'po': 'pocket',
    'hp': 'of hydrothermal precipitate',
    'led': 'ledge',
    'cre': 'crevice',
    'cha': 'channel',
    'cav': 'cavity',
    'cra': 'crack',
    'bu': 'burrow',
    'mo': 'mound',
    'ho': 'hollow',
    'tr': 'track',
    'sc': 'sediment-covered',
    'tu': 'tube formation of',
    'mu': 'mudstone',
    'm': 'mudstone',
    'du': 'dunes',
    'ri': 'rippled',
    'col': 'columnar',
    'cn': 'Cnidaria',
    'spo': 'Porifera',
    'org': 'organism',
    ' org': 'organism',
    'orgsp': 'Porifera',
    'bi': 'organism',
    'art': 'artificial reef',
    'cem': 'cement',
    'fib': 'fiber object',
    'met': 'metallic object',
    'tra': 'trash',
    'ord': 'ordnance',
    'made': 'object',
    'wre': 'wreck',
    'pla': 'plastic object',
    'tube': 'Animal-made tube',
    'mid': 'midwater'
}

# VARS shorthand for substrates
ROOTS = ['sed', 'nodmn', 'peb', 'cob', 'bou', 'blk', 'bed', 'chi', 'orgcn', 'orgal',
         'orgrho', 'orgsp', 'dead', 'man', 'rov', 'ven', 'org', 'bi', 'tube', 'mid']

# VARS substrates that don't have a shorthand
SAMES = ['organism', 'man-made trash', 'Animal-made tube', 'debris', 'wood', 
         'sediment', 'pebble', 'cobble', 'boulder', 'bedrock', 'midwater', 'surface', 'chimney', "bacterial mat"]

"""
Suffixes and prefixes are additional descriptors added to a root. For example, 'scbedmn' consists of a prefix ('sc'), 
a root ('bed'), and a suffix ('mn'). These will be added together and the final translation will be 
'sediment-covered bedrock with manganese crust'.
"""
SUFFIXES = ['mn', 'pi', 'a', 'b', 't', 'po', 'hp']
SUFFIXES_FORMS = ['led', 'cre', 'cha', 'cav', 'cra', 'bu', 'mo', 'ho', 'tr', 'du', 'ven', 'chi']
PREFIXES = ['dik', 'fl', 'sc', 'tu', 'mu', 'ri', 'col', 'c', 'l', 'm']
SUFFIXES_DEAD = ['cn', 'spo', ' org', 'bi']
SUFFIXES_MAN = ['art', 'cem', 'fib', 'met', 'tra', 'ord', 'made', 'wre', 'pla']

ALL_AFFIXES = SUFFIXES + SUFFIXES_FORMS + PREFIXES + SUFFIXES_DEAD + SUFFIXES_MAN
ALL_AFFIXES.sort(key=len, reverse=True)

UCH_LOCATION_MESSAGE = ("Location data for annotations collected on archaeological sites are generalized to "
                        "protect against the risk of harm to the sites and are guided by federal legislation "
                        "regarding heritage preservation responsibilities specified in the Sunken Military Craft "
                        "Act and the National Historic Preservation Act of 1966 (36 CFR § 800.5).")
