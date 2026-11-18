"""配置测试只读临时 .env，不读取开发者真实配置。"""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from doclens.config import ModelConfig, PROJECT_ROOT, load_config


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / ".env"
        environment = patch.dict(os.environ, {}, clear=True)
        environment.start()
        self.addCleanup(environment.stop)

    def test_defaults_and_missing_key(self):
        with self.assertRaisesRegex(ValueError, "DEEPSEEK_API_KEY"):
            load_config(self.path)
        with self.assertRaises(ValueError):
            ModelConfig("   ")
        self.path.write_text("DEEPSEEK_API_KEY=fake-file-key\n")
        config = load_config(self.path)
        self.assertEqual(config.model, "deepseek-flash")
        self.assertEqual(config.base_url, "https://api.deepseek.com")
        self.assertNotIn(config.api_key, repr(config))

    def test_environment_overrides_file(self):
        self.path.write_text("DEEPSEEK_API_KEY=fake-file-key\nDEEPSEEK_MODEL=file-model\n")
        os.environ.update(DEEPSEEK_API_KEY=" fake-env-key ", DEEPSEEK_MODEL="env-model",
                          DEEPSEEK_BASE_URL="https://api.deepseek.com/v1/")
        config = load_config(self.path)
        self.assertEqual(config.api_key, "fake-env-key")
        self.assertEqual(config.model, "env-model")
        self.assertEqual(config.base_url, "https://api.deepseek.com/v1")

    def test_unofficial_endpoint_rejected_for_direct_callers(self):
        for url in ["https://example.com", "http://api.deepseek.com", "https://api.deepseek.com.evil.invalid"]:
            with self.subTest(url=url), self.assertRaisesRegex(ValueError, "official DeepSeek"):
                ModelConfig("fake-key", base_url=url)

    def test_default_env_path_is_source_root_without_reading_it(self):
        os.environ["DEEPSEEK_API_KEY"] = "fake-key"
        expected_root = Path(__file__).resolve().parents[2]
        self.assertEqual(PROJECT_ROOT, expected_root)
        with patch("doclens.config.load_dotenv") as loader:
            load_config()
        loader.assert_called_once_with(expected_root / ".env", override=False)
