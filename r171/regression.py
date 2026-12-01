"""Selected offline suite, no model/native or broker prerequisites."""
import unittest
from r146.test_strategy import Tests as Strategy
from r151.test_admission import Tests as Admission

def main():
    loader=unittest.TestLoader()
    suite=loader.loadTestsFromNames(['r171.test_integration','r170.test_contract','r170.test_bridge',
        'r169.test_tiers','r168.test_continuity','r147.test_events','r147.test_forecast'])
    for c,skip in [(Strategy,'test_plan_and_native'),(Admission,'test_actual_inference_handoff')]:
        suite.addTests(c(n) for n in loader.getTestCaseNames(c) if n!=skip)
    return not unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful()

if __name__=='__main__':raise SystemExit(main())
