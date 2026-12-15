"""Reproduce the explicitly labelled retrospective I1–I4 calculation model.

This is separate from calculate_control.py, which requires actual customer
acceptance and complete primary timesheets. No acceptance records are invented.
"""
import argparse
import csv
import io
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / 'docs/control'


def rows(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def number(value):
    return f'{value:,.2f}'.replace(',', ' ').replace('.', ',')


def calculate():
    config = json.loads((CONTROL / 'calculation-model.json').read_text())
    assert config['mode'] == 'retrospective_model'
    units = rows(CONTROL / 'calculation-units.csv')
    hours = rows(CONTROL / 'calculation-hours.csv')
    stories = rows(CONTROL / 'calculation-stories.csv')
    baseline = {u['ID']: u for u in rows(CONTROL / 'control-units.csv')}
    assert len({u['unit_id'] for u in units}) == len(units)
    assert set(baseline) == {u['unit_id'] for u in units}
    assert sum(float(u['budget']) for u in units) == config['BAC']
    for u in units:
        b = baseline[u['unit_id']]
        assert float(u['budget']) == float(b['Бюджет руб'])
        assert int(u['planned_iteration']) == int(b['Плановая итерация'])
        assert not u['earned_iteration'] or 0 <= int(u['earned_iteration']) <= 4
    rates = {r['Исполнитель']: float(r['Ставка руб/ч']) for r in rows(CONTROL / 'rates.csv')}
    assert len(hours) == 25 and len({(h['iteration'], h['person']) for h in hours}) == 25
    for h in hours:
        assert float(h['rate']) == rates[h['person']]
        assert float(h['hours']) > 0
        assert abs(float(h['cost']) - float(h['hours']) * float(h['rate'])) < .001
    for n in (3, 4):
        assert sum(float(h['hours']) for h in hours if int(h['iteration']) == n) == 15
        assert sum(float(h['cost']) for h in hours if int(h['iteration']) == n) == 11400
    assert len(stories) == 18 and len({s['story'] for s in stories}) == 18
    output = []
    for n in range(1, 5):
        pv = sum(float(u['budget']) for u in units if int(u['planned_iteration']) <= n)
        earned = [u for u in units if u['earned_iteration'] and int(u['earned_iteration']) <= n]
        ev = sum(float(u['budget']) for u in earned)
        ac = sum(float(h['cost']) for h in hours if int(h['iteration']) <= n)
        cost = sum(float(h['cost']) for h in hours if int(h['iteration']) == n)
        cpi, spi = ev / ac, ev / pv
        etc = (config['BAC'] - ev) / cpi
        done = [s for s in stories if int(s['iteration']) == n and s['done'] == 'true']
        result = dict(iteration=n, mode=config['mode'], as_of=config['as_of'],
                      BAC=config['BAC'], PV=pv, EV=ev, AC=ac, CV=ev-ac,
                      SV=ev-pv, CPI=cpi, SPI=spi, ETC=etc, EAC=ac+etc,
                      VAC=config['BAC']-ac-etc,
                      velocity=sum(float(s['sp']) for s in done),
                      iteration_hours=sum(float(h['hours']) for h in hours if int(h['iteration']) == n),
                      iteration_cost=cost,
                      cumulative_hours=sum(float(h['hours']) for h in hours if int(h['iteration']) <= n),
                      earned_units=[u['unit_id'] for u in earned],
                      completed_stories=[s['story'] for s in done])
        assert 0 <= ev <= pv <= config['BAC']
        assert all(math.isfinite(result[k]) for k in ('PV','EV','AC','CV','SV','CPI','EAC','VAC','velocity'))
        output.append(result)
    return config, output


def artifacts():
    config, results = calculate()
    generated = {}
    for m in results:
        n = m['iteration']
        directory = ROOT / f'docs/phase-{n+4}'
        formulas = [
            ('BAC', 'Сумма бюджета единиц ИСР', '43 000 + 33 500 + 18 560 + 48 840 + 23 900', m['BAC'], 'руб.'),
            ('PV', 'Σ бюджетов с плановой итерацией ≤ n', ' + '.join(number(sum(float(u['budget']) for u in rows(CONTROL/'calculation-units.csv') if int(u['planned_iteration']) == i)) for i in range(n+1)), m['PV'], 'руб.'),
            ('EV', 'Σ бюджетов технически готовых единиц модели', f"{len(m['earned_units'])} единиц; перечень в calculations.json", m['EV'], 'руб.'),
            ('AC', 'Σ часы × ставка, от I0 до текущей итерации', ' + '.join(number(sum(float(h['cost']) for h in rows(CONTROL/'calculation-hours.csv') if int(h['iteration']) == i)) for i in range(n+1)), m['AC'], 'руб.'),
            ('CV', 'EV − AC', f"{number(m['EV'])} − {number(m['AC'])}", m['CV'], 'руб.'),
            ('SV', 'EV − PV', f"{number(m['EV'])} − {number(m['PV'])}", m['SV'], 'руб.'),
            ('CPI', 'EV / AC', f"{number(m['EV'])} / {number(m['AC'])}", m['CPI'], 'коэф.'),
            ('SPI', 'EV / PV', f"{number(m['EV'])} / {number(m['PV'])}", m['SPI'], 'коэф.'),
            ('ETC', '(BAC − EV) / CPI', f"({number(m['BAC'])} − {number(m['EV'])}) / {m['CPI']:.8f}", m['ETC'], 'руб.'),
            ('EAC', 'AC + (BAC − EV) / CPI', f"{number(m['AC'])} + {number(m['ETC'])}", m['EAC'], 'руб.'),
            ('VAC', 'BAC − EAC', f"{number(m['BAC'])} − {number(m['EAC'])}", m['VAC'], 'руб.'),
            ('velocity', 'Σ SP полностью готовых историй итерации', ' + '.join(s['sp'] for s in rows(CONTROL/'calculation-stories.csv') if s['story'] in m['completed_stories']), m['velocity'], 'SP/итерацию'),
        ]
        stream = io.StringIO(newline='')
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(['Показатель','Формула','Подстановка','Значение','Единица'])
        writer.writerows((k, f, s, f'{v:.8f}', unit) for k, f, s, v, unit in formulas)
        generated[directory/'data/calculations.csv'] = '\ufeff'+stream.getvalue()
        generated[directory/'data/calculations.json'] = json.dumps(m, ensure_ascii=False, indent=2)+'\n'
        md = f'# Расчёт показателей I{n}\n\nСостояние на {config["as_of"]}. Расчётная ретроспективная модель.\n\n{config["note"]}\n\n'
        md += '| Показатель | Формула | Подстановка | Результат |\n| --- | --- | --- | --- |\n'
        md += '\n'.join(f'| {k} | {f} | {s} | {number(v)} {unit} |' for k,f,s,v,unit in formulas)
        md += '\n\nВсе денежные показатели накопительные, включая подготовительный этап I0. AC итерации отдельно: '+number(m['iteration_cost'])+' руб. SV выражается в рублях, а не в днях.\n\n'
        md += 'EV начисляется по правилу 0/100 для целой бюджетной единицы; частично готовые результаты не засчитываются. Расчётная velocity использует техническую готовность и оценки SP модели. Подтверждённая заказчиком velocity определяется только после протокола приёмки.\n\n'
        md += 'Высокий CPI связан с повторным использованием реализации и малым объёмом адаптации; это не оценка эффективности разработки продукта с нуля. EAC является механическим прогнозом при сохранении CPI. Остаточные функции могут потребовать другой оценки ETC. Денежные выплаты не учитываются как факт без финансовых документов.\n\n'
        md += 'Исходные данные: [бюджетные единицы](../control/calculation-units.csv), [часы и ставки](../control/calculation-hours.csv), [истории и SP](../control/calculation-stories.csv).\n\n'
        md += 'Воспроизведение: `python3 scripts/calculate_iterations.py`; проверка: `python3 scripts/calculate_iterations.py --check` из корня репозитория. Суммы считаются без промежуточного округления. Строгий расчёт по первичным данным: `scripts/calculate_control.py`.\n'
        generated[directory/'calculations.md'] = md
    stream = io.StringIO(newline='')
    keys = ['iteration','PV','EV','AC','CV','SV','CPI','SPI','EAC','VAC','velocity','iteration_hours','iteration_cost']
    writer = csv.DictWriter(stream, fieldnames=keys, lineterminator='\n', extrasaction='ignore')
    writer.writeheader(); writer.writerows(results)
    generated[CONTROL/'iteration-metrics.csv'] = '\ufeff'+stream.getvalue()
    return generated


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    generated = artifacts()
    for path, content in generated.items():
        if args.check:
            assert path.exists() and path.read_bytes() == content.encode('utf-8'), f'Stale calculation: {path}'
        else:
            path.write_bytes(content.encode('utf-8'))
    print(f'OK: {len(generated)} calculation artifacts, four iterations, all budgets and formulas reconciled')
