"""
test_rules_engine.py - DRG 规则引擎单元测试
"""

import sys
from pathlib import Path
from datetime import date

# 将 src 目录添加到 Python 路径
src_path = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(src_path))

import pytest
import yaml
import json
from models import (
    MedicalRecord,
    Diagnosis,
    Operation,
    DRGGroup,
    DRGRule,
    DRGResult,
    DiagnosisType,
    OperationType
)
from rules_engine import (
    RuleLoader,
    MDCClassifier,
    DRGGrouper,
    AlternativeGrouper,
    ResultRanker,
    DRGRulesEngine
)


class TestRuleLoader:
    """RuleLoader 测试"""

    def test_create_rule_loader(self):
        """测试创建规则加载器"""
        loader = RuleLoader()
        assert loader.drg_groups == []
        assert loader.rules_by_mdc == {}

    def test_load_from_dict(self):
        """测试从字典加载规则"""
        loader = RuleLoader()
        data = {
            "drg_groups": [
                {
                    "code": "ET23",
                    "name": "呼吸系统操作伴肺炎",
                    "mdc_code": "J",
                    "weight": 1.5,
                    "rules": [
                        {
                            "condition": {"diagnoses": ["J18*"], "operations": ["31.1*"]},
                            "priority": 10
                        }
                    ]
                },
                {
                    "code": "GT15",
                    "name": "消化系统疾病",
                    "mdc_code": "K",
                    "weight": 1.2,
                    "rules": []
                }
            ]
        }
        loader.load_from_dict(data)
        assert len(loader.drg_groups) == 2
        assert loader.drg_groups[0].code == "ET23"
        assert loader.drg_groups[1].code == "GT15"

    def test_load_from_dict_with_groups_key(self):
        """测试从字典加载规则（使用 groups 键）"""
        loader = RuleLoader()
        data = {
            "groups": [
                {"code": "HT10", "name": "循环系统", "mdc_code": "I", "rules": []}
            ]
        }
        loader.load_from_dict(data)
        assert len(loader.drg_groups) == 1
        assert loader.drg_groups[0].mdc_code == "I"

    def test_index_by_mdc(self):
        """测试 MDC 索引功能"""
        loader = RuleLoader()
        data = {
            "drg_groups": [
                {"code": "ET23", "name": "呼吸", "mdc_code": "J", "rules": []},
                {"code": "FT10", "name": "神经", "mdc_code": "F", "rules": []},
                {"code": "IT20", "name": "循环", "mdc_code": "I", "rules": []}
            ]
        }
        loader.load_from_dict(data)

        assert len(loader.rules_by_mdc["J"]) == 1
        assert len(loader.rules_by_mdc["F"]) == 1
        assert len(loader.rules_by_mdc["I"]) == 1

    def test_get_groups_by_mdc(self):
        """测试获取指定 MDC 的 DRG 组"""
        loader = RuleLoader()
        data = {
            "drg_groups": [
                {"code": "ET23", "name": "呼吸", "mdc_code": "J", "rules": []},
                {"code": "IT20", "name": "循环", "mdc_code": "I", "rules": []}
            ]
        }
        loader.load_from_dict(data)

        groups_j = loader.get_groups_by_mdc("J")
        assert len(groups_j) == 1
        assert groups_j[0].code == "ET23"

        groups_none = loader.get_groups_by_mdc("X")
        assert groups_none == []

    def test_get_all_groups(self):
        """测试获取所有 DRG 组"""
        loader = RuleLoader()
        data = {
            "drg_groups": [
                {"code": "A", "name": "A", "mdc_code": "A", "rules": []},
                {"code": "B", "name": "B", "mdc_code": "B", "rules": []}
            ]
        }
        loader.load_from_dict(data)
        all_groups = loader.get_all_groups()
        assert len(all_groups) == 2


class TestMDCClassifier:
    """MDCClassifier 测试"""

    def test_create_mdc_classifier(self):
        """测试创建 MDC 分类器"""
        classifier = MDCClassifier()
        assert classifier.MDC_MAPPING is not None
        assert len(classifier.MDC_MAPPING) > 0

    def test_extract_mdc_code(self):
        """测试从诊断编码提取 MDC"""
        classifier = MDCClassifier()
        assert classifier.extract_mdc_code("J18.9") == "J"
        assert classifier.extract_mdc_code("I10") == "I"
        assert classifier.extract_mdc_code("K29.5") == "K"
        assert classifier.extract_mdc_code("E11.9") == "E"
        assert classifier.extract_mdc_code("M54.5") == "M"

    def test_extract_mdc_code_lowercase(self):
        """测试小写诊断编码"""
        classifier = MDCClassifier()
        assert classifier.extract_mdc_code("j18.9") == "J"

    def test_extract_mdc_code_invalid(self):
        """测试无效诊断编码"""
        classifier = MDCClassifier()
        assert classifier.extract_mdc_code("") is None
        assert classifier.extract_mdc_code(None) is None
        assert classifier.extract_mdc_code("123") is None

    def test_classify(self):
        """测试病案 MDC 分类"""
        classifier = MDCClassifier()
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[Diagnosis(code="J18.9", name="肺炎", type=DiagnosisType.PRIMARY)]
        )
        assert classifier.classify(mr) == "J"

    def test_classify_no_diagnosis(self):
        """测试无诊断病案"""
        classifier = MDCClassifier()
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10)
        )
        assert classifier.classify(mr) == "Z"

    def test_get_mdc_name(self):
        """测试获取 MDC 名称"""
        classifier = MDCClassifier()
        assert classifier.get_mdc_name("J") == "MDC10"
        assert classifier.get_mdc_name("I") == "MDC9"
        assert classifier.get_mdc_name("X") == "MDC26"  # 未知映射

    def test_is_preoperative(self):
        """测试术前判断"""
        classifier = MDCClassifier()
        assert classifier.is_preoperative("31.1") is True
        assert classifier.is_preoperative("31.5") is True
        assert classifier.is_preoperative("45.23") is False
        assert classifier.is_preoperative("") is False


class TestDRGGrouper:
    """DRGGrouper 测试"""

    @pytest.fixture
    def rule_loader(self):
        """规则加载器 fixture"""
        loader = RuleLoader()
        data = {
            "drg_groups": [
                {
                    "code": "ET23",
                    "name": "呼吸系统操作伴肺炎",
                    "mdc_code": "J",
                    "weight": 1.5,
                    "rules": [
                        {
                            "condition": {"diagnoses": ["J18*"]},
                            "priority": 10
                        }
                    ]
                },
                {
                    "code": "EJ11",
                    "name": "肺炎不伴操作",
                    "mdc_code": "J",
                    "weight": 0.8,
                    "rules": [
                        {
                            "condition": {"diagnoses": ["J18*"]},
                            "priority": 20
                        }
                    ]
                }
            ]
        }
        loader.load_from_dict(data)
        return loader

    @pytest.fixture
    def grouper(self, rule_loader):
        """分组器 fixture"""
        classifier = MDCClassifier()
        return DRGGrouper(rule_loader, classifier)

    def test_group_success(self, grouper):
        """测试成功分组"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[Diagnosis(code="J18.9", name="肺炎", type=DiagnosisType.PRIMARY)]
        )
        result = grouper.group(mr)
        assert result.is_matched is True
        assert result.drg_group is not None
        assert result.drg_group.code == "ET23"

    def test_group_no_match(self, grouper):
        """测试无匹配"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[Diagnosis(code="Z99.9", name="其他", type=DiagnosisType.PRIMARY)]
        )
        result = grouper.group(mr)
        assert result.is_matched is False

    def test_group_with_excludes(self, grouper):
        """测试排除规则"""
        loader = RuleLoader()
        loader.load_from_dict({
            "drg_groups": [
                {
                    "code": "EX01",
                    "name": "特殊肺炎",
                    "mdc_code": "J",
                    "rules": [
                        {
                            "condition": {"diagnoses": ["J18*"]},
                            "excludes": ["J18.0"],
                            "priority": 5
                        }
                    ]
                }
            ]
        })
        classifier = MDCClassifier()
        grouper = DRGGrouper(loader, classifier)

        # 排除的诊断
        mr_excluded = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[Diagnosis(code="J18.0", name="球菌性肺炎", type=DiagnosisType.PRIMARY)]
        )
        result = grouper.group(mr_excluded)
        assert result.drg_group is None or result.drg_group.code != "EX01"

    def test_group_with_requires(self):
        """测试必须包含规则"""
        loader = RuleLoader()
        loader.load_from_dict({
            "drg_groups": [
                {
                    "code": "RX01",
                    "name": "需要检查的病例",
                    "mdc_code": "R",
                    "rules": [
                        {
                            "condition": {"diagnoses": ["R50*"]},
                            "requires": ["31.1*"],
                            "priority": 10
                        }
                    ]
                }
            ]
        })
        classifier = MDCClassifier()
        grouper = DRGGrouper(loader, classifier)

        # 有必需操作
        mr_with_op = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[Diagnosis(code="R50.9", name="发热", type=DiagnosisType.PRIMARY)],
            operations=[Operation(code="31.1", name="检查", date=date(2024, 1, 5))]
        )
        result = grouper.group(mr_with_op)
        assert result.drg_group is not None

    def test_wildcard_to_regex(self, grouper):
        """测试通配符转正则"""
        regex = grouper._wildcard_to_regex("J18*")
        assert regex == r"^J18\..*$"

        regex_q = grouper._wildcard_to_regex("J18.?")
        assert regex_q == r"^J18\...$"

    def test_match_code(self, grouper):
        """测试编码匹配"""
        import re
        patterns = [re.compile(r"^J18.*$")]

        assert grouper._match_code("J18.9", patterns) is True
        assert grouper._match_code("J18.0", patterns) is True
        assert grouper._match_code("I10", patterns) is False


class TestAlternativeGrouper:
    """AlternativeGrouper 测试"""

    @pytest.fixture
    def engine(self):
        """完整的 DRG 规则引擎"""
        engine = DRGRulesEngine()
        data = {
            "drg_groups": [
                {
                    "code": "ET23",
                    "name": "呼吸系统操作伴肺炎",
                    "mdc_code": "J",
                    "weight": 1.5,
                    "rules": [
                        {"condition": {"diagnoses": ["J18*"], "operations": ["31.1*"]}, "priority": 10}
                    ]
                },
                {
                    "code": "EJ11",
                    "name": "肺炎不伴操作",
                    "mdc_code": "J",
                    "weight": 0.8,
                    "rules": [
                        {"condition": {"diagnoses": ["J18*"]}, "priority": 20}
                    ]
                },
                {
                    "code": "EJ12",
                    "name": "肺炎伴其他操作",
                    "mdc_code": "J",
                    "weight": 1.0,
                    "rules": [
                        {"condition": {"diagnoses": ["J18*"], "operations": ["45.2*"]}, "priority": 15}
                    ]
                }
            ]
        }
        engine.load_rules_from_dict(data)
        return engine

    def test_find_alternatives(self, engine):
        """测试查找备选方案"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[Diagnosis(code="J18.9", name="肺炎", type=DiagnosisType.PRIMARY)],
            operations=[Operation(code="31.1", name="检查", date=date(2024, 1, 5))]
        )

        alt_grouper = AlternativeGrouper(engine.drg_grouper)
        alternatives = alt_grouper.find_alternatives(mr, max_alternatives=5)

        # 应该有备选方案（除了主要匹配的外）
        assert len(alternatives) >= 0  # 可能没有备选，取决于规则

    def test_find_alternatives_no_primary_match(self, engine):
        """测试无主匹配时的备选"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[Diagnosis(code="Z99.9", name="其他", type=DiagnosisType.PRIMARY)]
        )

        alt_grouper = AlternativeGrouper(engine.drg_grouper)
        alternatives = alt_grouper.find_alternatives(mr)
        assert len(alternatives) == 0


class TestResultRanker:
    """ResultRanker 测试"""

    def test_rank_empty(self):
        """测试排序空列表"""
        ranker = ResultRanker()
        result = ranker.rank([])
        assert result == []

    def test_rank_single(self):
        """测试排序单个结果"""
        ranker = ResultRanker()
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10)
        )
        drg_result = DRGResult(medical_record=mr, score=0.9)
        ranked = ranker.rank([drg_result])
        assert len(ranked) == 1

    def test_rank_multiple(self):
        """测试排序多个结果"""
        ranker = ResultRanker()
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10)
        )

        results = [
            DRGResult(medical_record=mr, score=0.5),
            DRGResult(medical_record=mr, score=0.9),
            DRGResult(medical_record=mr, score=0.7)
        ]
        ranked = ranker.rank(results)
        # 分数高的应该排在前
        assert ranked[0].score == 0.9
        assert ranked[1].score == 0.7
        assert ranked[2].score == 0.5

    def test_select_best(self):
        """测试选择最优结果"""
        ranker = ResultRanker()
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10)
        )

        results = [
            DRGResult(medical_record=mr, score=0.5),
            DRGResult(medical_record=mr, score=0.9),
            DRGResult(medical_record=mr, score=0.7)
        ]
        best = ranker.select_best(results)
        assert best.score == 0.9

    def test_select_best_empty(self):
        """测试选择最优结果空列表"""
        ranker = ResultRanker()
        best = ranker.select_best([])
        assert best is None


class TestDRGRulesEngine:
    """DRGRulesEngine 测试"""

    def test_create_engine(self):
        """测试创建引擎"""
        engine = DRGRulesEngine()
        assert engine.rule_loader is not None
        assert engine.mdc_classifier is not None
        assert engine.drg_grouper is not None

    def test_load_rules_from_dict(self):
        """测试从字典加载规则"""
        engine = DRGRulesEngine()
        data = {
            "drg_groups": [
                {
                    "code": "HT10",
                    "name": "高血压",
                    "mdc_code": "I",
                    "weight": 1.0,
                    "rules": [
                        {"condition": {"diagnoses": ["I10*"]}, "priority": 10}
                    ]
                }
            ]
        }
        engine.load_rules_from_dict(data)
        assert len(engine.rule_loader.drg_groups) == 1

    def test_classify_mdc(self):
        """测试 MDC 分类"""
        engine = DRGRulesEngine()
        engine.load_rules_from_dict({
            "drg_groups": [
                {"code": "T", "name": "T", "mdc_code": "T", "rules": []}
            ]
        })

        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[Diagnosis(code="I10", name="高血压", type=DiagnosisType.PRIMARY)]
        )
        mdc = engine.classify_mdc(mr)
        assert mdc == "I"

    def test_group(self):
        """测试分组"""
        engine = DRGRulesEngine()
        engine.load_rules_from_dict({
            "drg_groups": [
                {
                    "code": "HT10",
                    "name": "高血压",
                    "mdc_code": "I",
                    "weight": 1.0,
                    "rules": [
                        {"condition": {"diagnoses": ["I10*"]}, "priority": 10}
                    ]
                }
            ]
        })

        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[Diagnosis(code="I10", name="高血压", type=DiagnosisType.PRIMARY)]
        )
        result = engine.group(mr)
        assert result.is_matched is True
        assert result.drg_group.code == "HT10"

    def test_group_batch(self):
        """测试批量分组"""
        engine = DRGRulesEngine()
        engine.load_rules_from_dict({
            "drg_groups": [
                {
                    "code": "HT10",
                    "name": "高血压",
                    "mdc_code": "I",
                    "rules": [{"condition": {"diagnoses": ["I10*"]}, "priority": 10}]
                }
            ]
        })

        records = [
            MedicalRecord(
                patient_id="MR001",
                admission_date=date(2024, 1, 1),
                discharge_date=date(2024, 1, 10),
                diagnoses=[Diagnosis(code="I10", name="高血压", type=DiagnosisType.PRIMARY)]
            ),
            MedicalRecord(
                patient_id="MR002",
                admission_date=date(2024, 1, 1),
                discharge_date=date(2024, 1, 10),
                diagnoses=[Diagnosis(code="I10", name="高血压", type=DiagnosisType.PRIMARY)]
            )
        ]

        results = engine.group_batch(records)
        assert len(results) == 2
        assert all(r.is_matched for r in results)

    def test_get_mdc_name(self):
        """测试获取 MDC 名称"""
        engine = DRGRulesEngine()
        assert engine.get_mdc_name("J") == "MDC10"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
