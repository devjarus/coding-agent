from export_checks import ExportCheck


class Privacy(ExportCheck):
    def test_dec_csv_redaction(self):
        self.privacy("csv")

    def test_dec_json_redaction(self):
        self.privacy("json")

    def test_dec_xml_redaction(self):
        self.privacy("xml")

    def test_dec_html_redaction(self):
        self.privacy("html")
