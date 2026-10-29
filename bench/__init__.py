"""Common runner of the benchmark (parts A and B).

bench.run runs on the host and drives the infrastructure (one database at a
time, metadata); the other modules run in the benchmark client container and
do the measurements. See README "Runner".
"""
