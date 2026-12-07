import unittest

from stations.geocoding import normalize_place_name as norm


class NormalizeTests(unittest.TestCase):
    def test_csv_and_gazetteer_names_meet_in_the_middle(self):
        pairs = [("St. Louis", "St. Louis city"), ("Gila Bend", "Gila Bend town"), ("Columbia", "Columbia borough"),
                 ("Nashville-Davidson", "Nashville-Davidson metropolitan government (balance)"),
                 ("Ft. Worth", "Fort Worth city"), ("O'Fallon", "O'Fallon city")]
        for csv_name, gaz_name in pairs:
            self.assertEqual(norm(csv_name), norm(gaz_name, strip_suffix=True), (csv_name, gaz_name))

    def test_suffix_only_stripped_at_the_end(self):
        self.assertEqual(norm("Cityview", strip_suffix=True), "cityview")
        self.assertEqual(norm("Town Creek town", strip_suffix=True), "town creek")


if __name__ == "__main__":
    unittest.main()
