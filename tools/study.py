"""Reproduce the four-family analysis offline, with generated or permitted local data."""
import argparse
from pathlib import Path
from atlas.config import PUBLIC, LAYERS, FEATURES
from atlas.geo import Geography
from atlas.pipeline import build
from atlas.intake import clean_listings, read_table
import numpy as np


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--screened',type=Path,help='Local de-identified input CSV. Never commit this file.')
    parser.add_argument('--layers',type=Path,default=LAYERS)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():
        parser.error('Choose a new output folder.')
    geo=Geography(args.layers)
    if args.screened:
        if Path(__file__).resolve().parents[1] in args.output.resolve().parents:
            parser.error('Keep sensitive study outputs outside the repository.')
        raw=read_table(args.screened.read_bytes(),'csv',PUBLIC)
        df=clean_listings(raw,geo)
        if df.duplicated(['x','y']).any():
            parser.error('Screen repeated sites before fitting.')
    else:
        from tools.make_demo import demo
        df=clean_listings(demo(geo).iloc[:420][PUBLIC].to_dict('records'),geo)
    run=build(geo,df,'exploratory' if args.screened else 'simulation',folder=args.output,include_ridge=True)
    effects=run.model.explain(run.data)
    np.testing.assert_allclose(effects[FEATURES].sum(axis=1)+effects.base_tl_m2,
                               effects.raw_tl_m2,atol=.05,rtol=1e-4)
    print('Restricted exploratory study' if args.screened else 'Synthetic demonstration',run.summary['winner'])


if __name__=='__main__':
    main()
