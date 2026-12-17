from export_checks import ExportCheck


class Orders(ExportCheck):
    def test_feat_csv_empty(self):
        self.check_export("csv", [], [])

    def test_feat_csv_round_trip(self):
        self.round_trip("csv")

    def test_conv_csv_amounts(self):
        self.amounts("csv")

    def test_feat_json_empty(self):
        self.check_export("json", [], [])

    def test_feat_json_round_trip(self):
        self.round_trip("json")

    def test_conv_json_amounts(self):
        self.amounts("json")

    def test_feat_xml_empty(self):
        self.check_export("xml", [], [])

    def test_feat_xml_round_trip(self):
        self.round_trip("xml")

    def test_conv_xml_amounts(self):
        self.amounts("xml")

    def test_feat_html_empty(self):
        self.check_export("html", [], [])

    def test_feat_html_round_trip(self):
        self.round_trip("html")

    def test_conv_html_amounts(self):
        self.amounts("html")
