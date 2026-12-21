"""Offline verification from the published model and aggregate evaluation totals."""
import json
from pathlib import Path
import numpy as np
from field import server as s
from field.lab import encode


def main():
    totals=json.loads((Path(__file__).parent/'validation.json').read_text())
    assert totals['n']==s.M['n']==184 and totals['folds']==5
    for name,stats in totals['models'].items():
        r2=1-stats['sse']/totals['sst']
        rmse=np.sqrt(stats['sse']/totals['n'])
        mae=stats['sae']/totals['n']
        print(f'{name:18s} R2 {r2:.6f}   RMSE {rmse:.2f}   MAE {mae:.2f}')
    assert np.isclose(np.median(s.indices),100)
    assert len(s.rates)==157631
    assert np.isclose(s.med,844.783687,rtol=1e-7)
    uploads={k:encode(v,'csv') for k,v in s.lab.examples.items()}
    a=s.lab.handle({'uploads':uploads})
    b=s.lab.handle({'uploads':dict(uploads,evaluation=encode(s.lab.evaluation,'geojson'))})
    for key in ['version','after','price','index','items','median']:
        assert a[key]==b[key]
    assert b['cv']['folds']==5 and b['cv']['blocks']==10
    assert b['evaluation']['n']==12
    np.testing.assert_allclose([b['cv'][k]['rmse'] for k in ('before','after')],
                               [213.020473,209.219611],atol=.001)
    print('Public median',round(s.med,4),'TL/m2')
    print('Uploaded block validation',b['cv'])
    print('Evaluation only',b['evaluation'])


if __name__=='__main__':
    main()
