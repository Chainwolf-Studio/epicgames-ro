import json
import unittest
from scraper import parse_index, extract

class ScraperTest(unittest.TestCase):
    def test_strict_country_and_dedup(self):
        offer = {"id":"a","namespace":"b","title":"Test"}
        good = {"sellerId":"1","sellerName":"Studio","contact":{"country":"România","city":"Cluj"},"offers":[offer,offer]}
        wrong = {"sellerId":"2","sellerName":"Romania Studio","contact":{"country":"France"},"offers":[{"id":"c","namespace":"d","title":"Romania"}]}
        unknown = {"sellerId":"3","contact":None,"offers":[]}
        data = {"__typename":"PaginatedPublisherIndex","data":[good,wrong,unknown],"paging":{"start":0,"count":100,"total":3}}
        parsed = parse_index("<script>" + json.dumps(data,separators=(",",":")) + "</script>")
        rows, pubs, missing = extract(parsed["data"],"Romania")
        self.assertEqual(list(rows),["b:a"])
        self.assertEqual(pubs,{"1"})
        self.assertEqual(missing,1)
        self.assertEqual(rows["b:a"]["city"],"Cluj")
    def test_missing_index(self):
        with self.assertRaises(ValueError):
            parse_index("<html>Blocked</html>")

if __name__ == "__main__":
    unittest.main()
