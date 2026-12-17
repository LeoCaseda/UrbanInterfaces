"""Pruebas de humo para la semántica de cobertura de relaciones del editor."""
import unittest

try:
    from urban_interfaces.application.services.rule_requirement_service import RuleRequirementService
except ModuleNotFoundError:
    from application.services.rule_requirement_service import RuleRequirementService


class RuleRequirementCoverageTests(unittest.TestCase):
    def setUp(self):
        self.service = RuleRequirementService()
        self.required = {
            "TRAZADO|TRAZADO",
            "PARCELARIO|PARCELARIO",
            "TRAZADO|PARCELARIO",
            "PARCELARIO|TRAZADO",
        }

    def test_internal_relations_require_at_least_one_effective_condition(self):
        data = {"reglas": {key: {} for key in self.required}}
        missing = self.service.missing_internal_rule_keys(self.required, data)
        self.assertEqual(
            missing,
            {"TRAZADO|TRAZADO", "PARCELARIO|PARCELARIO"},
        )

    def test_internal_relations_are_complete_with_a_rules_v2_condition(self):
        data = {
            "reglas": {
                "TRAZADO|TRAZADO": {
                    "1": {
                        "2": {
                            "type": "rules_v2",
                            "data": [[1, 1, 0]],
                            "int": 1.0,
                            "prob": 1.0,
                        }
                    }
                },
                "PARCELARIO|PARCELARIO": {
                    "1": {
                        "2": {
                            "type": "rules_v2",
                            "data": [[-1, 2, 1]],
                            "int": 0.8,
                            "prob": 0.75,
                        }
                    }
                },
                "TRAZADO|PARCELARIO": {},
                "PARCELARIO|TRAZADO": {},
            }
        }
        self.assertEqual(
            self.service.missing_internal_rule_keys(self.required, data),
            set(),
        )
        self.assertTrue(self.service.has_full_coverage(self.required, data))

    def test_empty_external_relations_are_valid_no_impact(self):
        data = {
            "reglas": {
                "TRAZADO|TRAZADO": {
                    "1": {"2": {"type": "rules_v2", "data": [[1, 1, 0]]}}
                },
                "PARCELARIO|PARCELARIO": {
                    "1": {"2": {"type": "rules_v2", "data": [[-1, 2, 1]]}}
                },
                "TRAZADO|PARCELARIO": {},
                "PARCELARIO|TRAZADO": {},
            }
        }
        self.assertTrue(self.service.is_rule_key_resolved("TRAZADO|PARCELARIO", data))
        self.assertTrue(self.service.is_rule_key_resolved("PARCELARIO|TRAZADO", data))


if __name__ == "__main__":
    unittest.main()
