@echo off
title EVO-CarPlay PC
py -3.14 "%~dp0ecp_pc.py"
if errorlevel 1 pause
