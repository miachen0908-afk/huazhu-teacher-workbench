import math

LEVELS = [[90, '优秀'], [80, '良好'], [70, '中等'], [60, '及格'], [0, '不合格']]


def task_maximum(rubric):
    return rubric.get('max', 100)


def generic_rubric():
    return {'levels': [{'min': minimum, 'name': name, 'words': [f'本任务评定为{name}']}
                       for minimum, name in LEVELS], 'dimensions': []}


def lighting_rubric():
    phrases = [
        ['光源逻辑清楚，明暗冷暖协调，关键细节充分', '因地制宜，光线贴合剧情，特色鲜明', '作品及材料完整，达到时长与格式要求', '报告清楚对应设计、实施和调整，个人贡献明确'],
        ['光线、影调和曝光控制较熟练，主要光源关系合理', '室内外光线适应现场，符合剧情并有一定特色', '完整完成任务，材料较齐全', '报告能说明主要设计与实施过程'],
        ['灯光控制有一定基础，层次或镜头用光不够稳定', '用光与内容基本相符，现场条件利用一般', '基本完成任务，主要材料齐全', '报告以过程为主，技术选择和调整说明不够充分'],
        ['具备基础布光与曝光控制，光源关系或影调存在明显问题', '室内外用光设计较简单，对剧情和情绪支撑有限', '基本达到主要任务要求，部分辅助记录不够完整', '报告能够对应作品，可辨认实际创作过程'],
        ['灯光技术控制不足，曝光或照明关系影响观看', '用光缺少合理设计，对剧情和情绪支撑不足', '主要任务未完成或核心材料严重缺失', '创作报告不足以评价实际创作过程'],
    ]
    labels = ['灯光技术控制', '室内外光线创作', '作品完成度', '个人创作报告']
    return {'levels': [{'min': minimum, 'name': name, 'words': row} for (minimum, name), row in zip(LEVELS, phrases)],
            'dimensions': [{'name': label, 'max': None, 'scope': '个人' if i == 3 else '小组',
                            'words': [[row[i]] for row in phrases]} for i, label in enumerate(labels)]}


def numeric(value, maximum=100):
    if isinstance(value, bool):
        raise ValueError('分数或权重必须是有效数字。')
    try:
        number = float(value)
    except (ValueError, TypeError) as error:
        raise ValueError('请填写分数或权重。') from error
    if not math.isfinite(number) or not 0 <= number <= maximum:
        raise ValueError(f'分数或权重须在 0 至 {maximum:g} 之间。')
    return number


def validate_plan(details):
    for fields in [('process', 'final'), ('attendance', 'assignments', 'participation')]:
        for key in fields:
            value = details.get(key)
            details[key] = None if value in (None, '') else numeric(value)
        values = [details[key] for key in fields if details[key] is not None]
        total = sum(values)
        if total > 100 + 1e-8 or (len(values) == len(fields) and not math.isclose(total, 100)):
            raise ValueError('权重完整时合计须为 100%。')
    return details


def validate_rubric(rubric, mode):
    maximum = numeric(task_maximum(rubric), 10000)
    if maximum <= 0:
        raise ValueError('任务总分须大于 0。')
    rubric['max'] = maximum
    levels = rubric['levels']
    for level in levels:
        level['min'] = numeric(level['min'], maximum)
        if not level['name'].strip() or not any(word.strip() for word in level['words']):
            raise ValueError('每个等级需要名称与评语。')
    mins = [level['min'] for level in levels]
    if not mins or mins != sorted(set(mins), reverse=True) or mins[-1] != 0:
        raise ValueError('等级下限须从高到低且最后一级为 0。')
    dimensions = rubric['dimensions']
    for dimension in dimensions:
        dimension['max'] = None if dimension.get('max') in (None, '') else numeric(dimension['max'], maximum)
        if not dimension['name'].strip() or dimension['scope'] not in ('个人', '小组'):
            raise ValueError('请填写维度名称并选择评分对象。')
        if len(dimension['words']) != len(levels):
            raise ValueError('分项评语须与评分档次对应。')
    if mode == '分项评分' and (not dimensions or any(not d['max'] for d in dimensions)
                              or not math.isclose(sum(d['max'] for d in dimensions), maximum)):
        raise ValueError(f'启用分项评分前，请确认各项满分，合计须为 {maximum:g} 分。')
    return rubric


def level_index(levels, score):
    return next(i for i, level in enumerate(levels) if score + 1e-8 >= level['min'])


def overall_words(rubric, score, selected=None):
    words = rubric['levels'][level_index(rubric['levels'], score)]['words']
    return [word for word in words if word in (selected or [])] or words


def appraisal_text(phrases):
    return '；'.join(dict.fromkeys(phrase.rstrip('。；') for phrase in phrases)) + '。'


def grade(task, data, is_group=False):
    rubric = task['rubric']
    maximum = task_maximum(rubric)
    dimensions = rubric['dimensions']
    if task['mode'] == '分项评分' and is_group:
        dimensions = [d for d in dimensions if d['scope'] == '小组']
    if task['mode'] == '分项评分':
        raw = data.get('parts', [])
        if not dimensions or len(raw) != len(dimensions):
            raise ValueError('请完成每个评分项。')
        parts = [numeric(value, dimension['max']) for value, dimension in zip(raw, dimensions)]
        total = round(sum(parts), 6)
        overall = total / sum(d['max'] for d in dimensions) * maximum
        use_tags = rubric.get('dimension_tags') is True
        phrases = [] if use_tags else list(overall_words(rubric, overall, data.get('overall_choices')))
        choices = data.get('choices', [])
        for index, (value, dimension) in enumerate(zip(parts, dimensions)):
            level = level_index(rubric['levels'], value / dimension['max'] * maximum)
            words = dimension['words'][level]
            if use_tags:
                selected = choices[index] if index < len(choices) else []
                if not isinstance(selected,list) or any(word not in words for word in selected):
                    raise ValueError('分项评语与当前档次不符，请重新选择。')
                phrases.extend(word for word in words if word in selected)
            elif words:
                selected = choices[index] if index < len(choices) else None
                phrases.append(selected if selected in words else words[0])
    else:
        total = numeric(data.get('score'), maximum)
        parts = []
        phrases = overall_words(rubric, total, data.get('choices'))
    return total, parts, appraisal_text(phrases) if phrases else ""
