import unittest

from archive_app.rubrics import grade, validate_rubric
from archive_app.task_documents import recognize


class TaskDocumentTests(unittest.TestCase):
    def test_identified_dimension_maxima_enable_sliders(self):
        draft = recognize('''考核题目：测试作品
提交要求：提交视频。
评分标准：满分100分
用光：60分
报告：40分
优秀（80-100分）：表现良好。
待提升（0-79分）：继续练习。
''', kind='期末作品')
        self.assertEqual(draft['mode'], '分项评分')
        self.assertEqual([(d['name'], d['max']) for d in draft['rubric']['dimensions']], [('用光', 60), ('报告', 40)])
        validate_rubric(draft['rubric'], draft['mode'])
        self.assertEqual(grade(draft, {'parts': [50, 35]})[2], '表现良好。')

    def test_final_exam_sections_and_words(self):
        draft = recognize('''课程考试试卷
一、题目
剧情短片灯光设计。
二、提交内容
提交成片和个人报告。
三、评分标准
期末作品按100分计，依据技术控制、作品完成度及个人报告综合评定。
1. 优秀（90—100分）
光线逻辑清楚，报告完整。
2. 良好（80—89分）
灯光符合场景；设计陈述清晰。
3. 及格（60—79分）
完成主要任务。
4. 不合格（0—59分）
核心材料缺失。
四、成绩占比
期末成绩占60%。''')
        self.assertEqual(draft['kind'], '期末作品')
        self.assertEqual(draft['title'], '剧情短片灯光设计')
        self.assertIn('提交成片和个人报告。', draft['requirements'])
        self.assertEqual([row['min'] for row in draft['rubric']['levels']], [90, 80, 60, 0])
        self.assertEqual(draft['rubric']['levels'][1]['words'], ['灯光符合场景', '设计陈述清晰'])
        self.assertTrue(all(dim['max'] is None for dim in draft['rubric']['dimensions']))
        validate_rubric(draft['rubric'], draft['mode'])

    def test_assignment_table_uses_original_point_scale(self):
        draft = recognize('''作业名称：人物布光
作业要求：完成实拍。
评分标准
等级\t分数区间\t评语
A档\t18－20分\t层次清晰。
B档\t12–17分\t曝光稳定；可优化背景。
C档\t0～11分\t缺少说明。''')
        self.assertEqual(draft['kind'], '平时作业')
        self.assertEqual(draft['rubric']['max'], 20)
        self.assertEqual(draft['rubric']['levels'][0]['sourceRange'], '18-20分')
        validate_rubric(draft['rubric'], draft['mode'])
        self.assertEqual(grade(draft, {'score': 18})[2], '层次清晰。')
        self.assertEqual(grade(draft, {'score': 17})[2], '曝光稳定；可优化背景。')
        with self.assertRaises(ValueError):
            grade(draft, {'score': 21})

    def test_missing_bounds_do_not_receive_invented_grades(self):
        draft = recognize('''作业名称：课堂实验
评分标准：
优秀：步骤清楚。
不合格：既无照片也无过程说明。''')
        self.assertIsNone(draft['rubric']['max'])
        self.assertIsNone(draft['rubric']['levels'][0]['min'])
        self.assertTrue(draft['warnings'])
        with self.assertRaises(ValueError):
            validate_rubric(draft['rubric'], draft['mode'])


if __name__ == '__main__':
    unittest.main()
