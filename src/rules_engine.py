"""
DRG 分组辅助核查工具 - DRG 规则引擎

实现基于规则的 DRG 分组引擎，包含规则加载、MDC分类、分组和排序功能
"""

import json
import fnmatch
import re
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional, Set, Tuple
from dataclasses import dataclass, field

import yaml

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
from performance import (
    cached_group,
    Timer,
    get_performance_monitor,
    create_optimized_matcher
)

# 配置日志
logger = logging.getLogger("drg_rules_engine")


class RuleLoader:
    """
    规则加载器

    负责从 YAML/JSON 文件加载 DRG 分组规则和组定义
    """

    def __init__(self):
        self.drg_groups: List[DRGGroup] = []
        self.rules_by_mdc: Dict[str, List[DRGGroup]] = {}

    def load_from_yaml(self, file_path: str) -> None:
        """
        从 YAML 文件加载 DRG 规则

        Args:
            file_path: YAML 文件路径
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"规则文件不存在: {file_path}")

        with open(path, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)

        if "drg_groups" in data:
            self.drg_groups = [DRGGroup.from_dict(g) for g in data["drg_groups"]]
        elif "groups" in data:
            self.drg_groups = [DRGGroup.from_dict(g) for g in data["groups"]]

        self._index_by_mdc()

    def load_from_json(self, file_path: str) -> None:
        """
        从 JSON 文件加载 DRG 规则

        Args:
            file_path: JSON 文件路径
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"规则文件不存在: {file_path}")

        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        if "drg_groups" in data:
            self.drg_groups = [DRGGroup.from_dict(g) for g in data["drg_groups"]]
        elif "groups" in data:
            self.drg_groups = [DRGGroup.from_dict(g) for g in data["groups"]]

        self._index_by_mdc()

    def load_from_dict(self, data: Dict[str, Any]) -> None:
        """
        从字典数据加载 DRG 规则

        Args:
            data: 包含 DRG 规则的字典
        """
        if "drg_groups" in data:
            self.drg_groups = [DRGGroup.from_dict(g) for g in data["drg_groups"]]
        elif "groups" in data:
            self.drg_groups = [DRGGroup.from_dict(g) for g in data["groups"]]

        self._index_by_mdc()

    def _index_by_mdc(self) -> None:
        """按 MDC 编码建立索引，加速 MDC 初筛"""
        self.rules_by_mdc.clear()
        for group in self.drg_groups:
            if group.mdc_code not in self.rules_by_mdc:
                self.rules_by_mdc[group.mdc_code] = []
            self.rules_by_mdc[group.mdc_code].append(group)

    def get_groups_by_mdc(self, mdc_code: str) -> List[DRGGroup]:
        """获取指定 MDC 下的所有 DRG 组"""
        return self.rules_by_mdc.get(mdc_code, [])

    def get_all_groups(self) -> List[DRGGroup]:
        """获取所有 DRG 组"""
        return self.drg_groups


class MDCClassifier:
    """
    MDC（主要诊断大类）分类器

    根据主诊断编码确定 MDC 分类，用于初步筛选可能的 DRG 组
    """

    # MDC 编码映射表（简化版，实际情况更复杂）
    MDC_MAPPING = {
        'A': 'MDC1',  # 传染病及寄生虫病
        'B': 'MDC2',  # 肿瘤
        'C': 'MDC3',  # 血液及免疫系统疾病
        'D': 'MDC4',  # 内分泌、营养及代谢疾病
        'E': 'MDC5',  # 精神障碍
        'F': 'MDC6',  # 神经系统疾病
        'G': 'MDC7',  # 眼疾病
        'H': 'MDC8',  # 耳疾病
        'I': 'MDC9',  # 循环系统疾病
        'J': 'MDC10',  # 呼吸系统疾病
        'K': 'MDC11',  # 消化系统疾病
        'L': 'MDC12',  # 皮肤疾病
        'M': 'MDC13',  # 肌肉骨骼系统疾病
        'N': 'MDC14',  # 泌尿生殖系统疾病
        'O': 'MDC15',  # 妊娠、分娩及产褥期
        'P': 'MDC16',  # 新生儿疾病
        'Q': 'MDC17',  # 其他原因
        'R': 'MDC18',  # 症状、体征及异常临床发现
        'S': 'MDC19',  # 损伤、中毒及外因
        'T': 'MDC20',  # 医疗照护相关
        'U': 'MDC21',  # 多发伤
        'V': 'MDC22',  # 烧伤
        'W': 'MDC23',  # 其他因素
        'X': 'MDC24',  # 精神障碍（备用）
        'Y': 'MDC25',  # 其他
        'Z': 'MDC26',  # 其他
    }

    # 术前与术后识别（用于判断是否为手术病例）
    PREOPERATIVE_PREFIXES = ['31.1', '31.2', '31.3', '31.4', '31.5', '31.6', '31.7', '31.8', '31.9']

    def __init__(self):
        self.mdc_pattern = re.compile(r'^([A-Z])(\d{2})?')

    def extract_mdc_code(self, diagnosis_code: str) -> Optional[str]:
        """
        从诊断编码提取 MDC 编码

        Args:
            diagnosis_code: ICD-10 诊断编码

        Returns:
            MDC 字母编码（如 'A', 'I', 'J'），无法识别返回 None
        """
        if not diagnosis_code:
            return None

        diagnosis_code = diagnosis_code.upper().strip()
        match = self.mdc_pattern.match(diagnosis_code)
        if match:
            return match.group(1)
        return None

    def classify(self, medical_record: MedicalRecord) -> str:
        """
        对病案进行 MDC 分类

        Args:
            medical_record: 病案对象

        Returns:
            MDC 字母编码
        """
        primary_diag = medical_record.primary_diagnosis
        if primary_diag:
            mdc_code = self.extract_mdc_code(primary_diag.code)
            if mdc_code:
                return mdc_code

        return 'Z'

    def get_mdc_name(self, mdc_code: str) -> str:
        """获取 MDC 编码对应的名称"""
        return self.MDC_MAPPING.get(mdc_code.upper(), 'MDC26')

    def is_preoperative(self, operation_code: str) -> bool:
        """判断是否为术前诊断性操作"""
        if not operation_code:
            return False
        # 检查是否匹配术前操作前缀（支持完整编码和前缀匹配）
        return any(operation_code.startswith(prefix) for prefix in self.PREOPERATIVE_PREFIXES)


class DRGGrouper:
    """
    DRG 分组器

    基于诊断和手术操作组合执行 DRG 分组
    """

    def __init__(self, rule_loader: RuleLoader, mdc_classifier: MDCClassifier):
        self.rule_loader = rule_loader
        self.mdc_classifier = mdc_classifier
        self._compile_patterns()

    def _compile_patterns(self) -> None:
        """预编译所有规则中的通配符模式"""
        for group in self.rule_loader.get_all_groups():
            for rule in group.rules:
                # 编译诊断模式
                if 'diagnoses' in rule.condition:
                    rule._compiled_diag_patterns = [
                        re.compile(self._wildcard_to_regex(p), re.IGNORECASE)
                        for p in rule.condition['diagnoses']
                    ]
                    # 创建优化的诊断匹配器
                    rule._diag_matcher = create_optimized_matcher(rule.condition['diagnoses'])
                else:
                    rule._compiled_diag_patterns = []
                    rule._diag_matcher = None

                # 编译手术模式
                if 'operations' in rule.condition:
                    rule._compiled_op_patterns = [
                        re.compile(self._wildcard_to_regex(p), re.IGNORECASE)
                        for p in rule.condition['operations']
                    ]
                    # 创建优化的手术匹配器
                    rule._op_matcher = create_optimized_matcher(rule.condition['operations'])
                else:
                    rule._compiled_op_patterns = []
                    rule._op_matcher = None

                # 编译排除模式
                if rule.excludes:
                    rule._exclude_matcher = create_optimized_matcher(rule.excludes)
                else:
                    rule._exclude_matcher = None

                # 编译必须包含模式
                if rule.requires:
                    rule._require_matcher = create_optimized_matcher(rule.requires)
                else:
                    rule._require_matcher = None

    def _wildcard_to_regex(self, pattern: str) -> str:
        """
        将通配符模式转换为正则表达式

        支持:
            * - 匹配任意字符
            ? - 匹配单个字符
            [abc] - 匹配字符集
        """
        pattern = pattern.replace('.', r'\.')
        pattern = pattern.replace('*', '.*')
        pattern = pattern.replace('?', '.')
        return f'^{pattern}$'

    def _match_code(self, code: str, patterns: List[re.Pattern]) -> bool:
        """检查编码是否匹配任一模式"""
        if not patterns:
            return True
        code_upper = code.upper()
        return any(p.match(code_upper) for p in patterns)

    def _check_excludes(self, medical_record: MedicalRecord, rule: DRGRule) -> bool:
        """检查是否命中排除规则（使用优化的匹配器）"""
        if not rule.excludes:
            return False

        # 使用预编译的匹配器
        if rule._exclude_matcher:
            for diag in medical_record.diagnoses:
                if rule._exclude_matcher(diag.code):
                    return True

            for op in medical_record.operations:
                if rule._exclude_matcher(op.code):
                    return True

        return False

    def _check_requires(self, medical_record: MedicalRecord, rule: DRGRule) -> bool:
        """检查是否满足必须包含的条件（使用优化的匹配器）"""
        if not rule.requires:
            return True

        # 使用预编译的匹配器
        if rule._require_matcher:
            for req_pattern in rule.requires:
                found = False
                for diag in medical_record.diagnoses:
                    if fnmatch.fnmatch(diag.code.upper(), req_pattern.upper()):
                        found = True
                        break
                if not found:
                    for op in medical_record.operations:
                        if fnmatch.fnmatch(op.code.upper(), req_pattern.upper()):
                            found = True
                            break
                if not found:
                    return False

        return True

    def _calculate_match_score(
        self,
        medical_record: MedicalRecord,
        group: DRGGroup,
        rule: DRGRule
    ) -> float:
        """
        计算分组匹配分数

        Args:
            medical_record: 病案对象
            group: DRG 组
            rule: 匹配的规则

        Returns:
            匹配分数 0.0-1.0
        """
        score = 0.5  # 基础分数

        primary_diag = medical_record.primary_diagnosis
        if primary_diag and 'diagnoses' in rule.condition:
            for diag_pattern in rule.condition['diagnoses']:
                if fnmatch.fnmatch(primary_diag.code.upper(), diag_pattern.upper()):
                    score += 0.3
                    break

        if 'operations' in rule.condition and medical_record.operations:
            for op in medical_record.operations:
                for op_pattern in rule.condition['operations']:
                    if fnmatch.fnmatch(op.code.upper(), op_pattern.upper()):
                        score += 0.2
                        break

        return min(score, 1.0)

    def group(self, medical_record: MedicalRecord) -> DRGResult:
        """
        对病案执行 DRG 分组

        Args:
            medical_record: 病案对象

        Returns:
            DRG 分组结果
        """
        result = DRGResult(medical_record=medical_record)

        mdc_code = self.mdc_classifier.classify(medical_record)
        candidate_groups = self.rule_loader.get_groups_by_mdc(mdc_code)

        if not candidate_groups:
            candidate_groups = self.rule_loader.get_all_groups()

        matched_groups: List[Tuple[DRGGroup, DRGRule, float]] = []

        for group in candidate_groups:
            for rule in group.rules:
                if self._check_excludes(medical_record, rule):
                    continue

                if not self._check_requires(medical_record, rule):
                    continue

                diag_matched = True
                if 'diagnoses' in rule.condition:
                    primary_diag = medical_record.primary_diagnosis
                    if not primary_diag:
                        diag_matched = False
                    else:
                        diag_matched = any(
                            fnmatch.fnmatch(primary_diag.code.upper(), p.upper())
                            for p in rule.condition['diagnoses']
                        )

                if not diag_matched:
                    continue

                op_matched = True
                if 'operations' in rule.condition:
                    op_matched = False
                    for op in medical_record.operations:
                        if any(
                            fnmatch.fnmatch(op.code.upper(), p.upper())
                            for p in rule.condition['operations']
                        ):
                            op_matched = True
                            break

                if not op_matched:
                    continue

                score = self._calculate_match_score(medical_record, group, rule)
                matched_groups.append((group, rule, score))

        if matched_groups:
            matched_groups.sort(key=lambda x: (x[0].rules[0].priority if x[0].rules else 100, -x[2]), reverse=False)
            best_group, best_rule, best_score = matched_groups[0]

            result.drg_group = best_group
            result.score = best_score
            result.matched_rules = [best_rule.condition] if best_rule else []
            result.alternative_groups = [g for g, _, _ in matched_groups[1:6]]
            result.reason = self._generate_reason(medical_record, best_group, best_rule)

            if result.alternative_groups:
                result.warnings.append(f"存在 {len(result.alternative_groups)} 个备选分组方案")

        else:
            result.warnings.append("未匹配到任何 DRG 分组规则")
            result.reason = "根据提供的诊断和手术信息，未能匹配到标准 DRG 分组"

        return result

    def _generate_reason(
        self,
        medical_record: MedicalRecord,
        group: DRGGroup,
        rule: DRGRule
    ) -> str:
        """生成中文分组原因说明"""
        primary_diag = medical_record.primary_diagnosis
        primary_diag_str = f"{primary_diag.code}（{primary_diag.name}）" if primary_diag else "未知"

        reason_parts = [f"主要诊断：{primary_diag_str}"]

        if medical_record.operations:
            op_names = [f"{op.code}（{op.name}）" for op in medical_record.operations[:3]]
            reason_parts.append(f"手术操作：{', '.join(op_names)}")

        if group:
            reason_parts.append(f"匹配 DRG 组：{group.code} {group.name}")

        return "；".join(reason_parts)


class AlternativeGrouper:
    """
    备选分组方案识别器

    识别同一病案可能的多个 DRG 分组方案
    """

    def __init__(self, drg_grouper: DRGGrouper):
        self.drg_grouper = drg_grouper

    def find_alternatives(
        self,
        medical_record: MedicalRecord,
        max_alternatives: int = 5
    ) -> List[DRGResult]:
        """
        查找备选分组方案

        Args:
            medical_record: 病案对象
            max_alternatives: 最大备选方案数量

        Returns:
            备选分组结果列表
        """
        primary_result = self.drg_grouper.group(medical_record)
        alternatives: List[DRGResult] = []

        if not primary_result.drg_group:
            return alternatives

        mdc_code = self.drg_grouper.mdc_classifier.classify(medical_record)
        all_groups = self.drg_grouper.rule_loader.get_groups_by_mdc(mdc_code)

        if not all_groups:
            all_groups = self.drg_grouper.rule_loader.get_all_groups()

        for group in all_groups:
            if group.code == primary_result.drg_group.code:
                continue

            if len(alternatives) >= max_alternatives:
                break

            alt_result = DRGResult(
                medical_record=medical_record,
                drg_group=group,
                score=0.0,
                reason=f"备选方案：{group.code} {group.name}"
            )
            alternatives.append(alt_result)

        return alternatives


class ResultRanker:
    """
    分组结果排序器

    对多个可能的分组结果进行排序，返回最优方案
    """

    def __init__(self):
        pass

    def rank(
        self,
        results: List[DRGResult]
    ) -> List[DRGResult]:
        """
        对分组结果排序

        排序规则：
        1. 匹配分数优先
        2. DRG 组优先级次之
        3. 有主诊断匹配的优先

        Args:
            results: 分组结果列表

        Returns:
            排序后的结果列表
        """
        def sort_key(result: DRGResult) -> Tuple[float, int, bool]:
            priority = 100
            if result.drg_group and result.drg_group.rules:
                priority = result.drg_group.rules[0].priority

            has_primary_match = any(
                r.get('diagnoses') and len(r.get('diagnoses', [])) > 0
                for r in result.matched_rules
            ) if result.matched_rules else False

            return (-result.score, priority, has_primary_match)

        return sorted(results, key=sort_key)

    def select_best(self, results: List[DRGResult]) -> Optional[DRGResult]:
        """
        选择最优分组结果

        Args:
            results: 分组结果列表

        Returns:
            最优分组结果，无结果时返回 None
        """
        if not results:
            return None

        ranked = self.rank(results)
        return ranked[0]


class DRGRulesEngine:
    """
    DRG 规则引擎（统一入口）

    整合规则加载、MDC 分类、分组、备选方案识别和结果排序
    """

    def __init__(self):
        self.rule_loader = RuleLoader()
        self.mdc_classifier = MDCClassifier()
        self.drg_grouper = DRGGrouper(self.rule_loader, self.mdc_classifier)
        self.alternative_grouper = AlternativeGrouper(self.drg_grouper)
        self.ranker = ResultRanker()

    def load_rules(self, file_path: str) -> None:
        """
        加载 DRG 规则

        Args:
            file_path: 规则文件路径（支持 YAML/JSON）
        """
        path = Path(file_path)
        suffix = path.suffix.lower()

        if suffix in ['.yaml', '.yml']:
            self.rule_loader.load_from_yaml(file_path)
        elif suffix == '.json':
            self.rule_loader.load_from_json(file_path)
        else:
            raise ValueError(f"不支持的规则文件格式: {suffix}")

        self.drg_grouper._compile_patterns()

    def load_rules_from_dict(self, data: Dict[str, Any]) -> None:
        """从字典加载规则"""
        self.rule_loader.load_from_dict(data)
        self.drg_grouper._compile_patterns()

    def classify_mdc(self, medical_record: MedicalRecord) -> str:
        """获取病案的 MDC 分类"""
        return self.mdc_classifier.classify(medical_record)

    @cached_group
    def group(self, medical_record: MedicalRecord) -> DRGResult:
        """
        对病案执行 DRG 分组

        Args:
            medical_record: 病案对象

        Returns:
            DRG 分组结果
        """
        with Timer("DRG分组", get_performance_monitor()):
            return self.drg_grouper.group(medical_record)

    def group_batch(
        self,
        medical_records: List[MedicalRecord]
    ) -> List[DRGResult]:
        """
        批量执行 DRG 分组

        Args:
            medical_records: 病案列表

        Returns:
            分组结果列表
        """
        return [self.group(mr) for mr in medical_records]

    def get_mdc_name(self, mdc_code: str) -> str:
        """获取 MDC 编码对应的名称"""
        return self.mdc_classifier.get_mdc_name(mdc_code)
