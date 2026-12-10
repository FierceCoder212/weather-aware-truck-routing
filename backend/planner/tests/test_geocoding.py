from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase

from planner.services import geocoding

PHOTON = {"features": [{"geometry": {"coordinates": [-95.94, 41.26]}, "properties": {"name": "Omaha", "state": "Nebraska", "country": "United States"}}]}
OPEN_METEO = {"results": [{"name": "Omaha", "admin1": "Nebraska", "country": "United States", "latitude": 41.26, "longitude": -95.94}]}


class GeocodingTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def fake(self, photon):
        def get_json(url, params, **kwargs):
            if "photon" in url:
                if isinstance(photon, Exception):
                    raise photon
                return photon
            return OPEN_METEO

        return mock.patch.object(geocoding, "get_json", side_effect=get_json)

    def test_uses_photon_when_available(self):
        with self.fake(PHOTON) as get_json:
            results = geocoding.search("omaha")
        self.assertEqual(results[0]["label"], "Omaha, Nebraska, United States")
        self.assertEqual(get_json.call_count, 1)

    def test_falls_back_when_photon_fails(self):
        with self.fake(geocoding.GeocodingError("timeout")):
            results = geocoding.search("omaha")
        self.assertEqual(results, [{"label": "Omaha, Nebraska, United States", "lat": 41.26, "lon": -95.94}])

    def test_falls_back_when_photon_finds_nothing(self):
        with self.fake({"features": []}) as get_json:
            geocoding.search("omaha")
        self.assertEqual(get_json.call_count, 2)

    def test_skips_photon_for_a_while_after_failure(self):
        with self.fake(geocoding.GeocodingError("timeout")):
            geocoding.search("omaha")
        with self.fake(PHOTON) as get_json:
            geocoding.search("dallas")
        self.assertEqual(get_json.call_count, 1)
        self.assertNotIn("photon", get_json.call_args.args[0])
