export const demoTask = {
  id: 'demo-statistics',
  demo: true,
  prompt: 'Добавь функцию mean для вычисления среднего значения. Обработай пустой список и добавь тесты для обычного случая, одного элемента и пустого списка.',
  agents: ['analyst', 'developer', 'reviewer'],
}

export const demoStages = ['created', 'fetching_repository', 'analyzing', 'developing', 'reviewing', 'revision', 'developing', 'reviewing', 'completed']

export const demoResult = {
  status: 'completed',
  analysis: {
    task_summary: 'В модуле stats.py нужна функция mean с явной обработкой пустого списка.',
    repository_summary: 'Небольшой Python-проект с тестами на pytest.',
    relevant_files: [{ path: 'stats.py', reason: 'Здесь находятся функции статистики.' }],
    implementation_plan: ['Добавить вычисление среднего в stats.py.', 'Описать три случая в tests/test_stats.py.'],
    acceptance_criteria: ['Для [2, 4, 6] результат равен 4.', 'Для [7] результат равен 7.', 'Для пустого списка возникает ValueError.'],
  },
  development: {
    summary: 'В stats.py добавлена функция mean. После ревью в тесты включён случай пустого списка.',
    changed_files: ['stats.py', 'tests/test_stats.py'],
    diff: [
      '--- a/stats.py', '+++ b/stats.py', '@@ -1 +1,7 @@', ' """Функции статистики."""',
      '+', '+', '+def mean(values):', '+    if not values:', '+        raise ValueError("empty sample")',
      '+    return sum(values) / len(values)', '--- /dev/null', '+++ b/tests/test_stats.py', '@@ -0,0 +1,13 @@',
      '+import pytest', '+', '+from stats import mean', '+', '+', '+def test_mean():',
      '+    assert mean([2, 4, 6]) == 4', '+    assert mean([7]) == 7', '+', '+',
      '+def test_empty_sample():', '+    with pytest.raises(ValueError):', '+        mean([])',
    ].join('\n'),
  },
  review: {
    status: 'approved', summary: 'В итоговом diff учтены все три критерия. Замечание по тесту пустого списка исправлено.',
    issues: [], required_changes: [],
  },
}
