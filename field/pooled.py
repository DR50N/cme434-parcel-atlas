"""Small, row-free ridge update state. See docs/STUDY.md for assumptions."""
import numpy as np


def curvature(x, scale, alpha):
    """Penalized Hessian / 2 in fixed centered, scaled coordinates."""
    center = x.mean(axis=0)
    z = (x - center) / scale
    return dict(center=center.tolist(), scale=scale.tolist(), alpha=float(alpha),
                gram=(z.T @ z + alpha * np.eye(z.shape[1])).tolist())


def update(state, count, x, residual):
    """Return an intercept and raw-slope increment for the combined objective."""
    center = np.asarray(state['center'])
    scale = np.asarray(state['scale'])
    z = (x - center) / scale
    design = np.column_stack((np.ones(len(z)), z))
    system = design.T @ design
    system[0, 0] += count
    system[1:, 1:] += state['gram']
    delta = np.linalg.solve(system, design.T @ residual)
    slopes = delta[1:] / scale
    return delta[0] - center @ slopes, slopes
