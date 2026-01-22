#!/usr/bin/env python
# coding: utf-8

# # AC Math 

# In[2]:


import numpy as np

class ACScheduler:
    """
    Adaptive Almgrenâ€“Chriss scheduler with dynamic parameter updates.
    Computes optimal trading trajectory Q(t) and rate v*(t).

    Parameters
    ----------
    Q0 : float
        Initial inventory (shares).
    T : float
        Total horizon in seconds.
    dt : float
        Control interval in seconds.
    sigma : float
        Realized price volatility ($ per sqrt(s)).
    eta : float
        Temporary impact coefficient.
    gamma : float or None
        Risk aversion. If None, derived from eta/(tau^2 * sigma^2).
    tau : float
        Target characteristic time constant (s). Smaller Ï„ â‡’ more aggressive unwind.
    """

    def __init__(self, Q0, T, dt, sigma, eta, gamma=None, tau=120.0):
        self.Q0 = float(Q0)
        self.T = float(max(T, 1e-9))
        self.dt = float(dt)
        self.sigma = float(max(sigma, 1e-12))
        self.eta = float(max(eta, 1e-12))
        self.tau = float(max(tau, 1e-6))
        # derive gamma if not provided
        self.gamma = float(gamma) if gamma is not None else self._derive_gamma()
        self.q_done = 0.0

    # ------------------------------------------------------------------
    # internal utilities
    # ------------------------------------------------------------------
    def _derive_gamma(self):
        """Compute gamma from tau = sqrt(eta / (gamma * sigma^2))."""
        return self.eta / (self.tau**2 * self.sigma**2)

    def _kappa(self):
        """Return AC decay constant Îº = sqrt(Î³ ÏƒÂ² / Î·)."""
        return np.sqrt(max(self.gamma, 1e-16) * self.sigma**2 / max(self.eta, 1e-16))

    # ------------------------------------------------------------------
    # main controls
    # ------------------------------------------------------------------
    def update_params(self, sigma=None, eta=None, gamma=None, tau=None):
        """
        Update model parameters dynamically (e.g., live volatility or depth changes).
        Automatically recomputes gamma if not provided.
        """
        if sigma is not None:
            self.sigma = float(max(sigma, 1e-12))
        if eta is not None:
            self.eta = float(max(eta, 1e-12))
        if tau is not None:
            self.tau = float(max(tau, 1e-6))
        if gamma is not None:
            self.gamma = float(gamma)
        else:
            self.gamma = self._derive_gamma()

    def target_inventory(self, t_elapsed):
        """Return theoretical inventory Q*(t)."""
        k = self._kappa()
        if t_elapsed >= self.T:
            return 0.0
        if k * self.T < 1e-6:
            return self.Q0 * (1 - t_elapsed / self.T)
        return self.Q0 * np.sinh(k * (self.T - t_elapsed)) / np.sinh(k * self.T)

    def target_rate(self, t_elapsed):
        """Return optimal trading rate v*(t) (shares per second)."""
        k = self._kappa()
        T_left = max(self.T - t_elapsed, 1e-9)
        Q_left = self.Q0 - self.q_done
        if k * T_left < 1e-6:
            return Q_left / T_left
        return k * Q_left / np.tanh(k * T_left)

    # ------------------------------------------------------------------
    # bookkeeping
    # ------------------------------------------------------------------
    def record_trade(self, qty):
        """Increment realized volume to adjust Q_left tracking."""
        self.q_done += qty


# In[ ]:




