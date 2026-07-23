import os
import re
import sys

def print_help():
    help_text = """
用法: python delete_files.py [选项]

选项:
  -h, --help            显示此帮助信息并退出

交互模式说明:
  运行脚本后会进入交互模式，用户需要选择删除方式：
    - 输入 0 表示“正选”：输入的文件名/正则是要删除的内容；
    - 输入 1 表示“反选”：输入的文件名/正则是要保留的内容；
  然后输入文件名或正则表达式，程序将列出待删除文件，并等待确认。

支持通配符（如 *.txt），也支持完整正则语法。
"""
    print(help_text)
    sys.exit(0)

def fnmatch_to_regex(pattern):
    """ 将类 shell 的通配符转换为正则表达式 """
    regex = re.escape(pattern)
    regex = regex.replace(r'\*', '.*').replace(r'\?', '.')
    return f"^{regex}$"

def main():
    if len(sys.argv) > 1:
        if sys.argv[1] in ("-h", "--help"):
            print_help()

    current_dir = os.getcwd()
    print(f"\n当前目录: {current_dir}")

    all_items = os.listdir(current_dir)
    files = [f for f in all_items if os.path.isfile(f)]

    if not files:
        print("当前目录中没有文件。")
        return

    print("\n当前目录下的文件列表：")
    for f in files:
        print(f" - {f}")

    # 正选 or 反选
    mode_input = input("\n请选择删除模式：\n  0 - 正选（输入是要删除的文件）\n  1 - 反选（输入是要保留的文件）\n请输入 0 或 1: ").strip()
    if mode_input not in ('0', '1'):
        print("无效输入，程序终止。")
        return

    is_positive_delete = (mode_input == '0')

    pattern = input("\n请输入你要操作的文件名或正则表达式（例如 *.txt 或 log_\\d+.log）：").strip()
    if not pattern:
        print("输入为空，程序终止。")
        return

    try:
        regex_pattern = re.compile(fnmatch_to_regex(pattern))
    except re.error as e:
        print(f"无效的正则表达式: {e}")
        return

    # 匹配要删除或保留的文件
    matched_files = [f for f in files if regex_pattern.fullmatch(f)]

    if is_positive_delete:
        delete_candidates = matched_files
        action_desc = "匹配到的文件将被删除"
    else:
        keep_files = matched_files
        delete_candidates = [f for f in files if f not in keep_files]
        action_desc = "未匹配到的文件将被删除"

    if not delete_candidates:
        print("\n没有匹配到任何符合条件的文件，无文件需删除。")
        return

    print(f"\n{action_desc}：")
    for f in delete_candidates:
        print(f" - {f}")

    confirm = input("\n确认删除这些文件吗？(y/N): ").strip().lower()
    if confirm == 'y':
        for f in delete_candidates:
            try:
                os.remove(f)
                print(f"已删除文件: {f}")
            except Exception as e:
                print(f"无法删除文件 {f}: {e}")
        print("\n删除完成。")
    else:
        print("操作取消。")

if __name__ == '__main__':
    main()
