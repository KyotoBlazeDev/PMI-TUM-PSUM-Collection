import io
import unittest
from unittest.mock import patch
from src.actions import bios_catalog
from src.providers import demo_snapshot


class Response(io.BytesIO):
    def __init__(self, content, url):
        super().__init__(content)
        self.url = url
    def geturl(self):
        return self.url


class CatalogTests(unittest.TestCase):
    def test_namespaces_and_numeric_comparison(self):
        s = demo_snapshot()
        s.data['product'] = [{'Name':'20X80000'}]
        s.data['os'] = [{'BuildNumber':'22631'}]
        s.data['bios'] = [{'SMBIOSBIOSVersion':'R1KET50W (1.9 )'}]
        urls = []
        def fetch(url,timeout):
            urls.append(url)
            content = b'<packages xmlns="example"><package><category>BIOS UEFI</category><location>https://download.lenovo.com/package.xml</location></package></packages>' if len(urls) == 1 else b'<Package version="1.10"><ReleaseDate>2026-01-01</ReleaseDate></Package>'
            return Response(content,url)
        with patch('urllib.request.urlopen',side_effect=fetch):
            result = bios_catalog(s)
        self.assertEqual(result['comparison'],'Update available')
        self.assertEqual(urls[0],'https://download.lenovo.com/catalog/20X8_Win11.xml')

    def test_unknown_installed_version_is_not_update_claim(self):
        s = demo_snapshot()
        s.data['product'] = [{'Name':'20X80000'}]
        s.data['os'] = [{'BuildNumber':'19045'}]
        s.data['bios'] = [{'SMBIOSBIOSVersion':'Unknown'}]
        def fetch(url,timeout):
            content = b'<packages><package><category>BIOS</category><location>https://download.lenovo.com/package.xml</location></package></packages>' if '/catalog/' in url else b'<Package version="1.10"/>'
            return Response(content,url)
        with patch('urllib.request.urlopen',side_effect=fetch):
            self.assertEqual(bios_catalog(s)['comparison'],'Unavailable')

    def test_descriptor_host_is_checked(self):
        s = demo_snapshot()
        s.data['os'] = [{'BuildNumber':'22631'}]
        content = b'<packages><package><category>BIOS</category><location>https://example.com/package.xml</location></package></packages>'
        with patch('urllib.request.urlopen',return_value=Response(content,'https://download.lenovo.com/catalog/DEMO_Win11.xml')) as get:
            with self.assertRaises(ValueError):
                bios_catalog(s)
            self.assertEqual(get.call_count,1)
