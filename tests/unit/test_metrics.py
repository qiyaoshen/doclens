"""手算指标边界和独立小规模距离表验证，不使用在线模型。"""

from itertools import product
import unittest

from doclens.evaluation.metrics import anls, exact_match, levenshtein


class MetricsTests(unittest.TestCase):
    def test_known_edit_distances(self):
        for left, right, expected in [("", "", 0), ("", "abc", 3), ("kitten", "sitting", 3),
                                      ("会议", "会期", 1), ("abc", "abc", 0)]:
            self.assertEqual(levenshtein(left, right), expected)

    def test_distance_against_independent_full_matrix(self):
        # 与生产代码的两行算法使用不同存储形式，穷举短字符串组合。
        words = [""] + ["".join(chars) for size in range(1, 4) for chars in product("ab", repeat=size)]
        for left in words:
            for right in words:
                matrix = [[0] * (len(right) + 1) for _ in range(len(left) + 1)]
                for i in range(len(left) + 1):
                    matrix[i][0] = i
                for j in range(len(right) + 1):
                    matrix[0][j] = j
                for i in range(1, len(left) + 1):
                    for j in range(1, len(right) + 1):
                        matrix[i][j] = min(matrix[i-1][j] + 1, matrix[i][j-1] + 1,
                                           matrix[i-1][j-1] + (left[i-1] != right[j-1]))
                self.assertEqual(levenshtein(left, right), matrix[-1][-1])

    def test_anls_strict_threshold_and_best_reference(self):
        self.assertEqual(anls("ab", ["ac"]), 0)  # 距离恰好 0.5 必须为零。
        self.assertAlmostEqual(anls("abc", ["abd"]), 2 / 3)
        self.assertEqual(anls("abcd", ["axyz"]), 0)
        self.assertEqual(anls("ABC", ["wrong", "abc"]), 1)

    def test_anls_and_em_normalization_are_distinct(self):
        self.assertAlmostEqual(anls(" abc ", ["ABC"]), 0.6)
        self.assertEqual(exact_match(" abc ", ["ABC"]), 1)
        self.assertEqual(exact_match("room  305", ["room 305"]), 0)
        self.assertEqual(exact_match("$3", ["3"]), 0)
        self.assertEqual(exact_match("03", ["3"]), 0)

    def test_blank_predictions_zero_and_invalid_references_rejected(self):
        for metric in [anls, exact_match]:
            for prediction in [None, "", " "]:
                self.assertEqual(metric(prediction, ["answer"]), 0)
            for refs in [[], [""], [1], "answer"]:
                with self.assertRaises(ValueError):
                    metric("answer", refs)
            with self.assertRaises(ValueError):
                metric(1, ["answer"])
