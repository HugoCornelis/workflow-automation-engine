"""Analytic trajectory of an ideal undamped harmonic oscillator, SI units."""
import csv
import math
import sys

mass = 2.0
stiffness = 8.0
amplitude = 0.25
omega = math.sqrt(stiffness / mass)
writer = csv.writer(sys.stdout, lineterminator='\n')
writer.writerow(['time_s', 'position_m', 'velocity_m_per_s', 'energy_j'])
for index in range(9):
    time = index * math.pi / 8
    position = amplitude * math.cos(omega * time)
    velocity = -amplitude * omega * math.sin(omega * time)
    energy = (mass * velocity**2 + stiffness * position**2) / 2
    writer.writerow([f'{value:.12g}' for value in (time, position, velocity, energy)])
