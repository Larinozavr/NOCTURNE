import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from source_status import describe_sources, package_problem_index

class SourceStatuses(unittest.TestCase):
    def setUp(self):
        self.packages=[
            {'source':'A.pdf','model':'M1','package':1,'parts':[]},
            {'source':'A.pdf','model':'M1','package':3,'parts':[]},
            {'source':'B.pdf','model':'M2','package':1,'parts':[]},
            {'source':'C.pdf','model':'M3','package':1,'parts':[]},
        ]
        self.issues=[
            {'part':'Болт 1','reason':'Неизвестная','description':'нет', 'packages':[
                {'source':'A.pdf','model':'M1','package':1,'qty':3},
                {'source':'B.pdf','model':'M2','package':1,'qty':7}]},
            {'part':'Гайка 2','reason':'Конфликт','description':'занято','packages':[
                {'source':'A.pdf','model':'M1','package':3,'qty':5}]},
        ]
    def test_group_and_priority(self):
        d={x['source']:x for x in describe_sources(self.packages,self.issues)}
        self.assertEqual(d['A.pdf']['status'],'conflict')
        self.assertEqual(d['A.pdf']['conflicts'],1)
        self.assertEqual(d['A.pdf']['unknown'],1)
        self.assertEqual(d['B.pdf']['status'],'unknown')
        self.assertEqual(d['C.pdf']['status'],'ok')
        self.assertEqual(len(d['A.pdf']['packages']),2)
    def test_per_package(self):
        idx=package_problem_index(self.packages,self.issues)
        self.assertEqual(idx[('A.pdf','M1',3)],[1,0])
        self.assertEqual(idx[('A.pdf','M1',1)],[0,1])
        self.assertEqual(idx[('C.pdf','M3',1)],[0,0])
    def test_empty(self):
        self.assertEqual(describe_sources([],[]),[])
    def test_duplicate_issue_entry_not_double_counted(self):
        issues=self.issues+[self.issues[1]]
        d={x['source']:x for x in describe_sources(self.packages,issues)}
        self.assertEqual(d['A.pdf']['conflicts'],1)
        idx=package_problem_index(self.packages,issues)
        self.assertEqual(idx[('A.pdf','M1',3)],[1,0])

if __name__=='__main__':unittest.main()
