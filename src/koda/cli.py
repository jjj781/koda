"""CLI 入口点，argparse 实现。"""
import argparse


def main() -> None:
    parser = argparse.ArgumentParser(prog="koda", description="Koda2 AI Coding Agent")
    parser.parse_args()
    print("Koda2 启动中...")
