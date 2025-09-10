import json
import tkinter as tk
from tkinter import scrolledtext, ttk, messagebox
import threading
import time
import logging

from openai.types.chat.chat_completion_assistant_message_param import FunctionCall
from pysc2.env import sc2_env
from pysc2.lib import actions, features, units
import sys
import numpy as np
from absl import flags
import traceback
import os
import Call_LLM
from Action_agent.functions import *
import ast

# 是否需要大模型决策
if_Call_LLM = True

os.environ["SC2PATH"] = "D:\StarCraft II"

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    filename='sc2_monitor.log'
)

# 解析pysc2的flags配置
FLAGS = flags.FLAGS
FLAGS(sys.argv)

# 从features模块导入关键枚举类
PlayerRelative = features.PlayerRelative
ScoreCumulative = features.ScoreCumulative
Player = features.Player


class SC2StatusMonitor:
    def __init__(self, root):
        self.root = root
        self.root.title("星际争霸2状态监控器 - 矿物资源监控")
        self.root.geometry("1000x650")
        self.root.minsize(900, 600)

        # 配置中文字体
        self.style = ttk.Style()
        self.style.configure(".", font=("SimHei", 10))

        # 状态变量
        self.game_running = False
        self.observation = None
        self.lock = threading.Lock()
        self.map_name = "DefeatZerglingsAndBanelings"
        self.env_started = False
        self.is_refreshing = False
        self.llm_decision = ""
        self.llm_full_response = ""
        self.llm_thread = None
        self.llm_decision_header = ""
        self.last_refresh_time = 0
        self.action_todo = []

        # 存储当前各标签页内容的变量
        self.current_resources = ""
        self.current_buildings = ""
        self.current_units = ""
        self.current_minerals = ""  # 矿物资源状态

        # 创建UI组件
        self.create_widgets()

        # 启动游戏环境线程
        self.start_game_thread()

    def create_widgets(self):
        """创建用户界面组件，包含矿物资源标签页"""
        # 顶部控制区
        control_frame = ttk.Frame(self.root, padding=10)
        control_frame.pack(fill=tk.X, side=tk.TOP)

        # 刷新按钮
        self.refresh_btn = ttk.Button(
            control_frame,
            text="🔄 刷新状态",
            command=self.update_status,
            width=15,
            style="Accent.TButton"
        )
        self.refresh_btn.pack(side=tk.LEFT, padx=10)

        # 进度提示标签
        self.progress_label = ttk.Label(control_frame, text="", foreground="#666666")
        self.progress_label.pack(side=tk.LEFT, padx=10)

        # 状态标签
        self.status_label = ttk.Label(control_frame, text="状态: 初始化中...")
        self.status_label.pack(side=tk.LEFT, padx=20)

        # 日志按钮
        self.log_btn = ttk.Button(
            control_frame,
            text="📄 查看日志",
            command=self.show_log,
            width=10
        )
        self.log_btn.pack(side=tk.RIGHT, padx=10)

        # 退出按钮
        self.exit_btn = ttk.Button(
            control_frame,
            text="❌ 退出",
            command=self.on_exit,
            width=10
        )
        self.exit_btn.pack(side=tk.RIGHT, padx=10)

        # 标签页容器
        self.notebook = ttk.Notebook(self.root, padding=10)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        # 1. 基础资源标签页
        self.resources_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.resources_frame, text="📊 基础资源")
        self.resources_text = scrolledtext.ScrolledText(
            self.resources_frame,
            wrap=tk.WORD,
            font=("SimHei", 10),
            state=tk.DISABLED
        )
        self.resources_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 2. 矿物资源标签页（晶体矿+瓦斯矿）
        self.minerals_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.minerals_frame, text="⛏️ 矿物状态")
        self.minerals_text = scrolledtext.ScrolledText(
            self.minerals_frame,
            wrap=tk.WORD,
            font=("SimHei", 10),
            state=tk.DISABLED
        )
        self.minerals_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 3. 建筑标签页
        self.buildings_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.buildings_frame, text="🏗️ 建筑状态")
        self.buildings_text = scrolledtext.ScrolledText(
            self.buildings_frame,
            wrap=tk.WORD,
            font=("SimHei", 10),
            state=tk.DISABLED
        )
        self.buildings_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 4. 单位标签页
        self.units_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.units_frame, text="⚔️ 单位状态")
        self.units_text = scrolledtext.ScrolledText(
            self.units_frame,
            wrap=tk.WORD,
            font=("SimHei", 10),
            state=tk.DISABLED
        )
        self.units_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 5. 大模型决策标签页
        self.llm_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.llm_frame, text="🤖 大模型决策")
        self.llm_text = scrolledtext.ScrolledText(
            self.llm_frame,
            wrap=tk.WORD,
            font=("SimHei", 10),
            state=tk.DISABLED,
            bg="#F8F9FA"
        )
        self.llm_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 配置按钮样式
        self.style.configure("Accent.TButton", foreground="#0066CC", font=("SimHei", 10, "bold"))

    # UI工具方法
    def _toggle_text_state(self, text_widget, state):
        try:
            text_widget.config(state=state)
        except Exception as e:
            stack_info = traceback.format_exc()
            error_msg = f"切换文本框状态失败: {str(e)}\n完整追溯:\n{stack_info}"
            logging.error(error_msg)

    def _update_status_label(self, text):
        try:
            self.root.after(0, lambda: self.status_label.config(text=text))
            logging.info(f"状态更新: {text}")
        except Exception as e:
            stack_info = traceback.format_exc()
            error_msg = f"更新状态标签失败: {str(e)}\n完整追溯:\n{stack_info}"
            logging.error(error_msg)

    def _update_progress_label(self, text):
        try:
            self.root.after(0, lambda: self.progress_label.config(text=text))
        except Exception as e:
            stack_info = traceback.format_exc()
            error_msg = f"更新进度标签失败: {str(e)}\n完整追溯:\n{stack_info}"
            logging.error(error_msg)

    def _update_llm_decision_ui(self, decision_content):
        def update_ui():
            self._toggle_text_state(self.llm_text, tk.NORMAL)
            self.llm_text.delete(1.0, tk.END)
            self.llm_text.insert(tk.END, decision_content)
            self._toggle_text_state(self.llm_text, tk.DISABLED)
            logging.info("大模型决策UI初始化完成")

        self.root.after(0, update_ui)

    def _on_llm_chunk(self, chunk_text):
        def update_ui():
            self.llm_full_response += chunk_text
            self._toggle_text_state(self.llm_text, tk.NORMAL)
            self.llm_text.insert(tk.END, chunk_text)
            self.llm_text.see(tk.END)
            self._toggle_text_state(self.llm_text, tk.DISABLED)
            total_length = len(self.llm_text.get(1.0, tk.END).strip()) - len(self.llm_decision_header.strip())
            self._update_progress_label(f"生成中（已接收 {total_length} 字符）...")

        self.root.after(0, update_ui)

    def _on_llm_finish(self):
        def update_ui():
            full_llm_message = self.llm_full_response
            print("=" * 50)
            print("大模型完整决策消息：")
            print(full_llm_message)
            print("=" * 50)
            logging.info(f"获取大模型完整决策（长度：{len(full_llm_message)} 字符）")

            try:
                all_need_actions = json.loads(full_llm_message)
                move_actions = master_control(self.observation, all_need_actions[0])
                with self.lock:
                    self.action_todo += move_actions
            except Exception as e:
                print(e)
                logging.error(f"解析大模型决策或执行动作失败：{str(e)}", exc_info=True)

            self.llm_full_response = ""
            self._toggle_text_state(self.llm_text, tk.NORMAL)
            self.llm_text.insert(tk.END, "\n\n" + "=" * 50 + "\n✅ 决策生成完毕，可按优先级执行")
            self.llm_text.see(tk.END)
            self._toggle_text_state(self.llm_text, tk.DISABLED)
            self.is_refreshing = False
            self.refresh_btn.config(state=tk.NORMAL)
            self._update_progress_label("✅ 刷新完成（含流式决策）")

        self.root.after(0, update_ui)

    def _on_llm_error(self, error_msg):
        def update_ui():
            self._toggle_text_state(self.llm_text, tk.NORMAL)
            self.llm_text.delete(1.0, tk.END)
            error_content = self.llm_decision_header + f"⚠️ 大模型调用失败：\n{error_msg[:500]}..."
            self.llm_text.insert(tk.END, error_content)
            self._toggle_text_state(self.llm_text, tk.DISABLED)
            self.is_refreshing = False
            self.refresh_btn.config(state=tk.NORMAL)
            self._update_progress_label("❌ 决策生成失败")
            self._show_error_message("大模型错误", error_msg[:300] + "...")

        self.root.after(0, update_ui)

    def show_log(self):
        try:
            with open('sc2_monitor.log', 'r', encoding='utf-8') as f:
                log_content = f.read()
            log_window = tk.Toplevel(self.root)
            log_window.title("调试日志")
            log_window.geometry("800x500")
            log_text = scrolledtext.ScrolledText(log_window, wrap=tk.WORD, font=("SimHei", 10))
            log_text.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
            log_text.insert(tk.END, log_content)
            log_text.config(state=tk.DISABLED)
        except Exception as e:
            stack_info = traceback.format_exc()
            error_msg = f"无法读取日志文件: {str(e)}\n完整追溯:\n{stack_info}"
            messagebox.showerror("日志错误", error_msg)
            logging.error(error_msg)

    # 游戏环境管理
    def start_game_thread(self):
        self._update_status_label("状态: 启动游戏线程...")
        self.game_thread = threading.Thread(target=self.run_game_env, daemon=True)
        self.game_thread.start()
        self.root.after(1000, self.check_game_status)

    def check_game_status(self):
        if not self.game_running:
            if not self.env_started:
                self._update_status_label("状态: 等待游戏环境启动...")
            else:
                self._update_status_label("状态: 游戏环境已关闭")
            self.root.after(1000, self.check_game_status)
        else:
            self._update_status_label(f"状态: 游戏运行中 - 地图: {self.map_name}")

    def run_game_env(self):
        try:
            self._update_status_label("状态: 尝试加载SC2环境...")
            logging.info("开始加载SC2环境")

            with sc2_env.SC2Env(
                    map_name=self.map_name,
                    players=[
                        sc2_env.Agent(sc2_env.Race.protoss),
                        sc2_env.Bot(sc2_env.Race.zerg, sc2_env.Difficulty.easy)
                    ],
                    agent_interface_format=features.AgentInterfaceFormat(
                        feature_dimensions=features.Dimensions(screen=84, minimap=64),
                        use_feature_units=False,
                        use_raw_actions=True,
                        use_raw_units=True,  # 启用原始单位数据，用于获取矿物信息
                        raw_resolution=64,
                        use_camera_position=True
                    ),
                    realtime=True,
                    step_mul=16,
                    game_steps_per_episode=0,
                    visualize=False,
                    save_replay_episodes=False
            ) as env:
                self.env_started = True
                self.game_running = True
                self._update_status_label(f"状态: 游戏环境加载成功 - 地图: {self.map_name}")
                logging.info("SC2环境加载成功，开始获取观测数据")

                while self.game_running:
                    with self.lock:
                        current_actions = self.action_todo.copy()
                        self.action_todo.clear()

                    if not current_actions:
                        timesteps = env.step(actions=[actions.FUNCTIONS.no_op()])
                    else:
                        print(current_actions)
                        for single_action in current_actions:
                            timesteps = env.step(actions=[single_action])
                        print(f"执行动作: {current_actions}")
                    with self.lock:
                        self.observation = timesteps[0]
                    time.sleep(0.1)

        except sc2_env.SC2EnvError as e:
            stack_info = traceback.format_exc()
            error_msg = f"SC2环境错误: {str(e)}\n"
            error_msg += "可能原因：\n1. 星际争霸2未正确安装\n"
            error_msg += f"2. 地图 {self.map_name} 不存在\n"
            error_msg += "3. SC2路径未正确配置（需用--sc2_path参数指定）\n"
            error_msg += f"完整追溯:\n{stack_info}"
            logging.error(error_msg)
            self._show_error_message("环境启动失败", error_msg)

        except Exception as e:
            stack_info = traceback.format_exc()
            error_msg = f"游戏环境异常: {str(e)}\n完整追溯:\n{stack_info}"
            logging.error(error_msg)
            self._show_error_message("程序错误", error_msg)

        finally:
            with self.lock:
                self.game_running = False
            self._update_status_label("状态: 游戏环境已关闭")
            logging.info("游戏环境线程结束")

    def _show_error_message(self, title, message):
        self.root.after(0, lambda: messagebox.showerror(title, message))

        def update_error_text():
            self._toggle_text_state(self.resources_text, tk.NORMAL)
            self.resources_text.insert(tk.END, f"【错误报告】\n{message}\n\n")
            self._toggle_text_state(self.resources_text, tk.DISABLED)

        self.root.after(0, update_error_text)

    # 矿物资源监控核心方法
    def is_mineral_field(self, unit_type_id):
        """判断单位是否为晶体矿"""
        if isinstance(unit_type_id, (np.ndarray, list)):
            unit_type_id = unit_type_id[0] if len(unit_type_id) > 0 else -1
        unit_type_id = int(unit_type_id)
        mineral_types = {
            int(units.Neutral.MineralField),
            int(units.Neutral.MineralField750),
            int(units.Neutral.BattleStationMineralField),
            int(units.Neutral.BattleStationMineralField750)
        }
        return unit_type_id in mineral_types

    def is_vespene_geyser(self, unit_type_id):
        """判断单位是否为瓦斯矿（Vespene Geyser），修正官方命名匹配问题"""
        if isinstance(unit_type_id, (np.ndarray, list)):
            unit_type_id = unit_type_id[0] if len(unit_type_id) > 0 else -1
        unit_type_id = int(unit_type_id)
        # 修正点：按官方枚举名更新瓦斯矿类型ID，包含普通+高容量版本
        geyser_types = {
            # 1. 中立瓦斯矿本体（普通+高容量）
            int(units.Neutral.VespeneGeyser),  # 普通瓦斯矿
            int(units.Neutral.RichVespeneGeyser),  # 高容量瓦斯矿（修正命名顺序）
            # 2. 人族提炼厂（普通+高容量）
            int(units.Terran.Refinery),  # 普通提炼厂
            int(units.Terran.RefineryRich),  # 高容量提炼厂（新增）
            # 3. 神族提炼厂（普通+高容量）
            int(units.Protoss.Assimilator),  # 普通同化器
            int(units.Protoss.AssimilatorRich),  # 高容量同化器（新增）
            # 4. 虫族提炼厂（普通+高容量）
            int(units.Zerg.Extractor),  # 普通萃取器
            int(units.Zerg.ExtractorRich)  # 高容量萃取器（新增）
        }
        return unit_type_id in geyser_types

    def get_mineral_state(self, unit):
        """获取晶体矿状态（剩余资源、采集状态）"""
        remaining = unit.mineral_contents if hasattr(unit, 'mineral_contents') else 0
        being_harvested = unit.order_length > 0

        if remaining <= 0:
            return ("🔘 已耗尽", f"剩余资源: {remaining}", "无采集")
        elif being_harvested:
            return ("🟢 采集中", f"剩余资源: {remaining}", "有工人采集")
        else:
            return ("⚪ 未采集", f"剩余资源: {remaining}", "无工人采集")

    def get_geyser_state(self, unit, raw_units):
        """获取瓦斯矿状态（归属、剩余资源、提炼厂状态）"""
        unit_type_id = int(unit.unit_type)

        # 处理提炼厂
        if unit_type_id in [int(units.Terran.Refinery), int(units.Protoss.Assimilator), int(units.Zerg.Extractor)]:
            alliance = unit.alliance
            if alliance == PlayerRelative.SELF:
                owner = "我方"
                owner_tag = "📌"
            elif alliance == PlayerRelative.ENEMY:
                owner = "敌方"
                owner_tag = "🔴"
            else:
                owner = "中立"
                owner_tag = "⚪"

            # 计算提炼厂状态
            health_pct = (unit.health / self.calculate_max_health(unit.health,
                                                                  unit.health_ratio)) * 100 if unit.health_ratio > 0 else 0
            refinery_state = "正常运行" if health_pct >= 50 else "受损"

            # 匹配关联的瓦斯矿
            geyser_remaining = 0
            for geyser in raw_units:
                if self.is_vespene_geyser(geyser.unit_type) and geyser.unit_type not in [
                    int(units.Terran.Refinery),
                    int(units.Protoss.Assimilator),
                    int(units.Zerg.Extractor)
                ]:
                    if abs(unit.x - geyser.x) < 5 and abs(unit.y - geyser.y) < 5:
                        geyser_remaining = geyser.vespene_contents if hasattr(geyser, 'vespene_contents') else 0
                        break

            return (f"{owner_tag} {owner}提炼厂", f"剩余瓦斯: {geyser_remaining}", refinery_state)
        else:
            # 处理未开发的瓦斯矿
            remaining = unit.vespene_contents if hasattr(unit, 'vespene_contents') else 0
            return ("⚪ 未开发瓦斯矿", f"剩余瓦斯: {remaining}", "无提炼厂")

    def update_minerals(self, obs):
        """更新晶体矿和瓦斯矿状态，包含target_id(Tag)"""
        self._toggle_text_state(self.minerals_text, tk.NORMAL)
        self.minerals_text.delete(1.0, tk.END)
        mineral_content = []

        try:
            raw_units = obs.raw_units
            if raw_units.size == 0:
                mineral_content.append("=== 矿物资源状态（晶体矿+瓦斯矿） ===")
                mineral_content.append("⚠️ 未检测到任何矿物资源，请确认地图加载正常")
                mineral_content_str = "\n".join(mineral_content)
                self.minerals_text.insert(tk.END, mineral_content_str + "\n")
                self.current_minerals = mineral_content_str
                return

            # 标题与说明
            mineral_content.append("=== 矿物资源状态（含target_id/Tag） ===")
            mineral_content.append("💡 target_id = 单位Tag（唯一标识符，用于精准操作矿物采集）")
            mineral_content.append("📌 晶体矿：提供晶体矿资源，工人可直接采集")
            mineral_content.append("📌 瓦斯矿：需建造提炼厂后采集，提供瓦斯资源\n")

            # 处理晶体矿
            # 新代码：只保留剩余矿物>0的晶体矿
            mineral_fields = [unit for unit in raw_units if self.is_mineral_field(unit.unit_type) and (
                        hasattr(unit, 'mineral_contents') and unit.mineral_contents > 0)]
            mineral_content.append("【1. 晶体矿状态】")

            if not mineral_fields:
                mineral_content.append("⚠️ 未检测到晶体矿")
            else:
                # 晶体矿统计
                mineral_counts = {}
                for unit in mineral_fields:
                    unit_name = self.get_unit_type_name(unit.unit_type)
                    mineral_counts[unit_name] = mineral_counts.get(unit_name, 0) + 1
                mineral_content.append("📊 晶体矿统计：")
                for name, count in sorted(mineral_counts.items()):
                    mineral_content.append(f"• {name}: {count}个")

                # 晶体矿详情（含target_id）
                mineral_content.append("\n📋 晶体矿详情（target_id=Tag）：")
                for idx, unit in enumerate(mineral_fields, 1):
                    target_id = unit.tag  # target_id即单位Tag
                    state_label, resource_desc, harvest_desc = self.get_mineral_state(unit)
                    unit_name = self.get_unit_type_name(unit.unit_type)
                    pos = f"({unit.x:.0f}, {unit.y:.0f})"
                    mineral_content.append(
                        f"{idx}. {unit_name} | target_id: {target_id} | 位置: {pos} | "
                        f"状态: {state_label} | {resource_desc} | {harvest_desc}"
                    )

            # 处理瓦斯矿
            # 新代码：分两类筛选瓦斯矿，均过滤资源耗尽的情况
            geysers = []
            for unit in raw_units:
                if self.is_vespene_geyser(unit.unit_type):
                    unit_type_id = int(unit.unit_type)
                    # 情况1：未开发的中立瓦斯矿（需剩余瓦斯>0）
                    if unit_type_id in [int(units.Neutral.VespeneGeyser), int(units.Neutral.RichVespeneGeyser)]:
                        if hasattr(unit, 'vespene_contents') and unit.vespene_contents > 0:
                            geysers.append(unit)
                    # 情况2：提炼厂（需关联的瓦斯矿剩余>0）
                    else:
                        # 匹配提炼厂关联的瓦斯矿，只保留关联瓦斯>0的提炼厂
                        geyser_remaining = 0
                        for g in raw_units:
                            if self.is_vespene_geyser(g.unit_type) and g.unit_type in [int(units.Neutral.VespeneGeyser),
                                                                                       int(units.Neutral.RichVespeneGeyser)]:
                                if abs(unit.x - g.x) < 5 and abs(unit.y - g.y) < 5:
                                    geyser_remaining = g.vespene_contents if hasattr(g, 'vespene_contents') else 0
                                    break
                        if geyser_remaining > 0:
                            geysers.append(unit)
            mineral_content.append("\n" + "-" * 60)
            mineral_content.append("【2. 瓦斯矿状态】")

            if not geysers:
                mineral_content.append("⚠️ 未检测到瓦斯矿")
            else:
                # 瓦斯矿统计
                geyser_counts = {}
                for unit in geysers:
                    unit_name = self.get_unit_type_name(unit.unit_type)
                    geyser_counts[unit_name] = geyser_counts.get(unit_name, 0) + 1
                mineral_content.append("📊 瓦斯矿统计：")
                for name, count in sorted(geyser_counts.items()):
                    mineral_content.append(f"• {name}: {count}个")

                # 瓦斯矿详情（含target_id）
                mineral_content.append("\n📋 瓦斯矿详情（target_id=Tag）：")
                for idx, unit in enumerate(geysers, 1):
                    target_id = unit.tag  # target_id即单位Tag
                    state_label, resource_desc, refinery_state = self.get_geyser_state(unit, raw_units)
                    unit_name = self.get_unit_type_name(unit.unit_type)
                    pos = f"({unit.x:.0f}, {unit.y:.0f})"
                    mineral_content.append(
                        f"{idx}. {unit_name} | target_id: {target_id} | 位置: {pos} | "
                        f"状态: {state_label} | {resource_desc} | 提炼厂状态: {refinery_state}"
                    )

            # 更新UI
            mineral_content_str = "\n".join(mineral_content)
            self.minerals_text.insert(tk.END, mineral_content_str + "\n")
            self.current_minerals = mineral_content_str
            logging.info("矿物资源状态更新完成（含target_id）")

        except Exception as e:
            stack_info = traceback.format_exc()
            error_msg = f"获取矿物资源信息出错: {str(e)}\n完整追溯:\n{stack_info}"
            self.minerals_text.insert(tk.END, error_msg + "\n")
            self.current_minerals = f"获取矿物资源信息出错: {str(e)}"
            logging.error(error_msg)

        self._toggle_text_state(self.minerals_text, tk.DISABLED)

    # 其他辅助方法
    def calculate_max_health(self, current_health, health_ratio):
        """计算最大生命值"""
        if health_ratio == 0 or current_health == 0:
            return current_health
        return round((current_health * 255) / health_ratio)

    def get_unit_type_name(self, unit_type_id):
        """获取单位类型的可读名称"""
        if isinstance(unit_type_id, np.ndarray):
            unit_type_id = int(unit_type_id.item()) if unit_type_id.size > 0 else -1
        elif isinstance(unit_type_id, list):
            unit_type_id = int(unit_type_id[0]) if len(unit_type_id) > 0 else -1
        else:
            unit_type_id = int(unit_type_id)

        for race in [units.Terran, units.Zerg, units.Protoss]:
            for name, member in race.__members__.items():
                race_id = member.value
                if isinstance(race_id, np.ndarray):
                    race_id = int(race_id.item()) if race_id.size > 0 else -1
                else:
                    race_id = int(race_id)

                if race_id == unit_type_id:
                    return f"{race.__name__}.{name}"

        return f"未知单位({unit_type_id})"

    def is_building(self, unit_type_id):
        """判断单位是否为建筑"""
        if isinstance(unit_type_id, (np.ndarray, list)):
            unit_type_id = unit_type_id[0] if len(unit_type_id) > 0 else -1
        unit_type_id = int(unit_type_id)

        terran_buildings = {
            int(units.Terran.CommandCenter), int(units.Terran.SupplyDepot), int(units.Terran.Barracks),
            int(units.Terran.Refinery), int(units.Terran.Factory), int(units.Terran.Starport),
            int(units.Terran.EngineeringBay), int(units.Terran.Armory), int(units.Terran.MissileTurret),
            int(units.Terran.Bunker)
        }

        protoss_buildings = {
            int(units.Protoss.Nexus), int(units.Protoss.Pylon), int(units.Protoss.Gateway),
            int(units.Protoss.Assimilator), int(units.Protoss.PhotonCannon)
        }

        zerg_buildings = {
            int(units.Zerg.Hatchery), int(units.Zerg.Lair), int(units.Zerg.Hive),
            int(units.Zerg.SpawningPool), int(units.Zerg.Extractor), int(units.Zerg.Spire),
            int(units.Zerg.EvolutionChamber), int(units.Zerg.SporeCrawler), int(units.Zerg.SpineCrawler)
        }

        all_buildings = terran_buildings | protoss_buildings | zerg_buildings
        return unit_type_id in all_buildings

    # 状态更新方法
    def integrate_and_print_all_content(self):
        """整合所有状态信息"""
        refresh_time = time.strftime('%Y-%m-%d %H:%M:%S')
        integration_header = f"=" * 80
        integration_header += f"\n📋 星际争霸2状态监控 - 完整数据快照（刷新时间：{refresh_time}）\n"
        integration_header += f"= 包含所有单位Tag/target_id，可用于精确操作和跟踪 =\n"
        integration_header += f"=" * 80 + "\n"

        integrated_content = integration_header
        integrated_content += f"\n【1. 基础资源状态】\n{self.current_resources}\n"
        integrated_content += f"-" * 80 + "\n"
        integrated_content += f"\n【2. 矿物资源状态（含target_id）】\n{self.current_minerals}\n"
        integrated_content += f"-" * 80 + "\n"
        integrated_content += f"\n【3. 建筑状态】\n{self.current_buildings}\n"
        integrated_content += f"-" * 80 + "\n"
        integrated_content += f"\n【4. 单位状态（兵力）】\n{self.current_units}\n"
        integrated_content += f"=" * 80 + "\n\n"

        print(integrated_content)
        logging.info("已生成包含矿物target_id的完整状态快照")
        return integrated_content

    def update_status(self):
        """更新所有状态信息"""
        current_time = time.time()
        if current_time - self.last_refresh_time < 2:
            messagebox.showinfo("冷却中", "请2秒后再刷新（避免频繁调用大模型）")
            return
        self.last_refresh_time = current_time

        if self.is_refreshing:
            return

        self.is_refreshing = True
        self._update_progress_label("正在准备刷新...")
        self.refresh_btn.config(state=tk.DISABLED)

        try:
            with self.lock:
                is_valid = (self.game_running and
                            self.observation is not None and
                            hasattr(self.observation, 'observation'))

            if not is_valid:
                self._toggle_text_state(self.resources_text, tk.NORMAL)
                self.resources_text.delete(1.0, tk.END)

                if not self.game_running:
                    msg = "刷新失败：游戏环境未运行\n"
                    msg += "请检查：\n1. 星际争霸2窗口是否正常打开\n"
                    msg += f"2. {self.map_name}地图是否加载成功"
                elif self.observation is None:
                    msg = "刷新失败：未获取到游戏观测数据\n"
                    msg += "请等待1-2秒后重试（环境需时间初始化）"
                else:
                    msg = "刷新失败：观测数据格式异常\n"
                    msg += "可能原因：SC2环境版本不兼容"

                self.resources_text.insert(tk.END, msg + "\n")
                self._toggle_text_state(self.resources_text, tk.DISABLED)
                logging.warning("刷新失败：" + msg)
                self._update_progress_label("刷新失败")
                self._update_llm_decision_ui(f"⚠️ 无法获取决策：{msg}")
                return

            self._update_progress_label("正在获取游戏数据...")
            with self.lock:
                obs = self.observation.observation

            # 校验必要属性
            required_attrs = ['player', 'score_cumulative', 'raw_units']
            if not all(hasattr(obs, attr) for attr in required_attrs):
                raise ValueError(f"观测数据缺失关键属性！需包含：{required_attrs}")

            # 更新各类状态
            self._update_progress_label("正在更新基础资源信息...")
            self.update_resources(obs)
            time.sleep(0.2)

            self._update_progress_label("正在更新矿物资源信息...")
            self.update_minerals(obs)  # 矿物资源更新
            time.sleep(0.2)

            self._update_progress_label("正在更新建筑信息...")
            self.update_buildings(obs)
            time.sleep(0.2)

            self._update_progress_label("正在更新单位信息...")
            self.update_units(obs)
            time.sleep(0.2)

            idle_tags = []
            all_units = obs.raw_units
            for unit in all_units:
                if unit.order_length == 0:
                    idle_tags.append(unit.tag)

            if if_Call_LLM:
                self._update_status_label(f"状态: 最后刷新于 {time.strftime('%H:%M:%S')}")
                self._update_progress_label("正在整合数据...")

                # 整合游戏数据
                game_data = self.integrate_and_print_all_content()

                # 初始化决策UI
                self.llm_decision_header = (
                    f"📅 决策生成时间: {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
                    f"{'=' * 60}\n"
                    "🔄 正在生成决策...（实时流式输出，请勿重复刷新）\n\n"
                )
                self.root.after(0, lambda: self._update_llm_decision_ui(self.llm_decision_header))

                # 停止旧的大模型线程
                if self.llm_thread and self.llm_thread.is_alive():
                    self._update_progress_label("⚠️ 等待上一次决策完成...")
                    self.llm_thread.join(timeout=3)

                # 启动新的流式调用线程
                self.llm_thread = threading.Thread(
                    target=Call_LLM.get_llm_decision,
                    args=(game_data,),
                    kwargs={
                        "chunk_callback": self._on_llm_chunk,
                        "finish_callback": self._on_llm_finish,
                        "error_callback": self._on_llm_error
                    },
                    daemon=True
                )
                self.llm_thread.start()
                logging.info("大模型流式调用线程已启动")

            else:
                # 未启用大模型时的提示
                self.llm_decision = (
                    "ℹ️ 未启用大模型决策（if_Call_LLM=False）\n"
                    "如需获取决策，请修改主程序顶部的`if_Call_LLM = True`并重启"
                )
                self._update_llm_decision_ui(self.llm_decision)
                # 恢复UI状态
                self.is_refreshing = False
                self.refresh_btn.config(state=tk.NORMAL)
                self._update_progress_label("✅ 刷新完成（未启用大模型）")

        except Exception as e:
            stack_info = traceback.format_exc()
            error_msg = f"刷新时出错: {str(e)}\n完整追溯:\n{stack_info}"
            logging.error(error_msg)
            self._show_error_message("刷新失败", error_msg)
            self._update_progress_label(f"刷新出错: {str(e)[:20]}...")
            self._update_llm_decision_ui(f"⚠️ 刷新异常：\n{str(e)}")
            # 恢复UI状态
            self.is_refreshing = False
            self.refresh_btn.config(state=tk.NORMAL)

        finally:
            if not (if_Call_LLM and self.llm_thread and self.llm_thread.is_alive()):
                self.is_refreshing = False
                self.refresh_btn.config(state=tk.NORMAL)
            # 3秒后清空进度标签
            self.root.after(3000, lambda: self._update_progress_label(""))

    def update_resources(self, obs):
        """更新基础资源状态信息"""
        self._toggle_text_state(self.resources_text, tk.NORMAL)
        self.resources_text.delete(1.0, tk.END)

        try:
            # 基础资源信息
            player_data = obs.player
            resource_info = [
                "=== 基础资源状态 ===",
                f"晶体矿: {player_data[Player.minerals]}",
                f"瓦斯: {player_data[Player.vespene]}",
                f"人口: {player_data[Player.food_used]}/{player_data[Player.food_cap]}",
                f"军队数量: {player_data[Player.army_count]}",
                f"工人数量: {player_data[Player.food_workers]}",
                f"闲置工人: {player_data[Player.idle_worker_count]}"
            ]

            # 累计得分信息
            score_data = obs.score_cumulative
            score_info = [
                "\n=== 累计统计 ===",
                f"总得分: {score_data[ScoreCumulative.score]}",
                f"累计采集晶体矿: {score_data[ScoreCumulative.collected_minerals]}",
                f"累计采集瓦斯: {score_data[ScoreCumulative.collected_vespene]}",
                f"摧毁敌方单位价值: {score_data[ScoreCumulative.killed_value_units]}",
                f"摧毁敌方建筑价值: {score_data[ScoreCumulative.killed_value_structures]}"
            ]

            # 拼接资源内容并更新UI
            resource_content = "\n".join(resource_info + score_info)
            self.resources_text.insert(tk.END, resource_content + "\n")
            self.current_resources = resource_content

        except Exception as e:
            stack_info = traceback.format_exc()
            error_msg = f"获取资源信息出错: {str(e)}\n完整追溯:\n{stack_info}"
            self.resources_text.insert(tk.END, error_msg + "\n")
            self.current_resources = f"获取资源信息出错: {str(e)}"
            logging.error(error_msg)

        self._toggle_text_state(self.resources_text, tk.DISABLED)

    def get_building_state(self, current_health, max_health, build_progress):
        """判断建筑物状态"""
        if 0 < build_progress < 100:
            progress_pct = round(build_progress, 1)
            return ("🟡 建造中", f"建造进度: {progress_pct}%")

        health_pct = (current_health / max_health) * 100 if max_health > 0 else 0
        if health_pct >= 100:
            return ("🟢 完好", "生命值: 满")
        elif 70 <= health_pct < 100:
            return ("🟠 轻度受伤", f"生命值: {round(health_pct, 1)}%")
        elif 30 <= health_pct < 70:
            return ("🟠 中度受伤", f"生命值: {round(health_pct, 1)}%")
        else:
            return ("🔴 重度受伤", f"生命值: {round(health_pct, 1)}%")

    def update_buildings(self, obs):
        """更新建筑状态信息"""
        self._toggle_text_state(self.buildings_text, tk.NORMAL)
        self.buildings_text.delete(1.0, tk.END)
        building_content = []

        try:
            raw_units = obs.raw_units
            if raw_units.size == 0:
                building_content.append("=== 建筑状态 ===")
                building_content.append("📌 友方建筑（我方）：未检测到任何单位")
                building_content.append("🔴 敌方建筑（对手）：未检测到任何单位")
                building_content_str = "\n".join(building_content)
                self.buildings_text.insert(tk.END, building_content_str + "\n")
                self.current_buildings = building_content_str
                return

            building_content.append("=== 建筑状态（含单位Tag） ===")
            building_content.append("💡 Tag是单位的唯一标识符，可用于精确操作和跟踪")

            # 友方建筑处理
            friendly_buildings = [
                unit for unit in raw_units
                if unit.alliance == PlayerRelative.SELF
                   and self.is_building(unit.unit_type)
            ]

            building_content.append("\n📌 友方建筑（我方）")
            if not friendly_buildings:
                building_content.append("未检测到友方建筑")
                building_content.append("提示：建造建筑后刷新查看详情\n")
            else:
                building_counts = {}
                for unit in friendly_buildings:
                    unit_name = self.get_unit_type_name(unit.unit_type)
                    building_counts[unit_name] = building_counts.get(unit_name, 0) + 1

                building_content.append("【友方建筑统计】")
                for name, count in sorted(building_counts.items()):
                    building_content.append(f"• {name}: {count}个")

                building_content.append("\n【友方建筑详情（含状态和Tag）】")
                for idx, unit in enumerate(friendly_buildings, 1):
                    unit_tag = unit.tag
                    print(unit.ValidActions())
                    current_health = unit.health
                    max_health = unit.health_ratio
                    build_progress = unit.build_progress
                    is_selected = unit.is_selected

                    calc_max_health = self.calculate_max_health(current_health, max_health)
                    state_label, state_desc = self.get_building_state(current_health, calc_max_health, build_progress)

                    unit_name = self.get_unit_type_name(unit.unit_type)
                    selected_str = "（已选中）" if is_selected else ""
                    health_str = f"生命值: {current_health}/{calc_max_health}"
                    order_id = [unit.order_id_0, unit.order_id_1]
                    unit_work_status = "空闲" if unit.order_length == 0 else self.get_unit_status(order_id)
                    building_content.append(
                        f"{idx}. {unit_name} | Tag: {unit_tag} | {health_str} | 血量: {state_label} | 状态: {unit_work_status} | {state_desc} {selected_str}"
                    )
                building_content.append("")

            # 敌方建筑处理
            enemy_buildings = [
                unit for unit in raw_units
                if unit.alliance == PlayerRelative.ENEMY
                   and self.is_building(unit.unit_type)
            ]

            building_content.append("🔴 敌方建筑（对手）")
            if not enemy_buildings:
                building_content.append("未检测到敌方建筑")
                building_content.append("提示：敌方建造建筑后刷新查看详情")
            else:
                enemy_building_counts = {}
                for unit in enemy_buildings:
                    unit_name = self.get_unit_type_name(unit.unit_type)
                    enemy_building_counts[unit_name] = enemy_building_counts.get(unit_name, 0) + 1

                building_content.append("【敌方建筑统计】")
                for name, count in sorted(enemy_building_counts.items()):
                    building_content.append(f"• {name}: {count}个")

                building_content.append("\n【敌方建筑详情（含状态和Tag）】")
                for idx, unit in enumerate(enemy_buildings, 1):
                    unit_tag = unit.tag
                    current_health = unit.health
                    max_health = unit.health_ratio
                    build_progress = unit.build_progress
                    is_selected = unit.is_selected

                    calc_max_health = self.calculate_max_health(current_health, max_health)
                    state_label, state_desc = self.get_building_state(current_health, calc_max_health, build_progress)

                    unit_name = self.get_unit_type_name(unit.unit_type)
                    selected_str = "（已选中）" if is_selected else ""
                    health_str = f"生命值: {current_health}/{calc_max_health}"

                    building_content.append(
                        f"{idx}. {unit_name} | Tag: {unit_tag} | {health_str} | 血量: {state_label} | {state_desc} {selected_str}"
                    )

            building_content_str = "\n".join(building_content)
            self.buildings_text.insert(tk.END, building_content_str + "\n")
            self.current_buildings = building_content_str

        except Exception as e:
            stack_info = traceback.format_exc()
            error_msg = f"获取建筑信息出错: {str(e)}\n完整追溯:\n{stack_info}"
            self.buildings_text.insert(tk.END, error_msg + "\n")
            self.current_buildings = f"获取建筑信息出错: {str(e)}"
            logging.error(error_msg)

        self._toggle_text_state(self.buildings_text, tk.DISABLED)

    def get_unit_status(self, order_id):
        """根据单位指令ID判断状态"""
        status = ""
        order_0, order_1 = int(order_id[0]), int(order_id[1])
        if order_0 == 0 and order_1 == 0:
            status += "空闲"
        elif order_0 != 0 and order_1 != 0:
            status = f"正在{actions.RAW_FUNCTIONS[order_0].name}, 下一步动作: {actions.RAW_FUNCTIONS[order_1].name}"
        else:
            status = f"正在{actions.RAW_FUNCTIONS[order_0].name}, 下一步动作: 无"
        return status

    def update_units(self, obs):
        """更新单位状态信息"""
        self._toggle_text_state(self.units_text, tk.NORMAL)
        self.units_text.delete(1.0, tk.END)
        unit_content = []

        try:
            raw_units = obs.raw_units
            if raw_units.size == 0:
                unit_content.append("=== 单位状态（兵力） ===")
                unit_content.append("📌 友方单位（我方兵力）：未检测到任何单位")
                unit_content.append("🔴 敌方单位（敌方兵力）：未检测到任何单位")
                unit_content_str = "\n".join(unit_content)
                self.units_text.insert(tk.END, unit_content_str + "\n")
                self.current_units = unit_content_str
                return

            unit_content.append("=== 单位状态（兵力，含单位Tag） ===")
            unit_content.append("💡 Tag是单位的唯一标识符，可用于精确操作和跟踪")

            # 友方单位处理
            friendly_military = [
                unit for unit in raw_units
                if unit.alliance == PlayerRelative.SELF
                   and not self.is_building(unit.unit_type)
            ]

            unit_content.append("\n📌 友方单位（我方兵力）")
            if not friendly_military:
                unit_content.append("未检测到友方兵力")
                unit_content.append("提示：训练单位（如陆战队员、SCV）后刷新查看详情\n")
            else:
                unit_counts = {}
                for unit in friendly_military:
                    unit_name = self.get_unit_type_name(unit.unit_type)
                    unit_counts[unit_name] = unit_counts.get(unit_name, 0) + 1

                unit_content.append("【友方兵力统计】")
                for name, count in sorted(unit_counts.items()):
                    unit_content.append(f"• {name}: {count}个")

                unit_content.append("\n【友方兵力详情（含状态和Tag）】")
                for idx, unit in enumerate(friendly_military, 1):
                    unit_tag = unit.tag
                    unit_type_id = unit.unit_type
                    current_health = unit.health
                    max_health = unit.health_ratio
                    order_id = [unit.order_id_0, unit.order_id_1]
                    is_selected = unit.is_selected

                    calc_max_health = self.calculate_max_health(current_health, max_health)
                    unit_name = self.get_unit_type_name(unit_type_id)
                    unit_work_status = "空闲" if unit.order_length == 0 else self.get_unit_status(order_id)
                    selected_str = "（已选中）" if is_selected else ""

                    unit_content.append(
                        f"{idx}. {unit_name} | Tag: {unit_tag} | 生命值: {current_health}/{calc_max_health} | "
                        f"状态: {unit_work_status} | {selected_str}"
                    )
                unit_content.append("")

            # 敌方单位处理
            enemy_military = [
                unit for unit in raw_units
                if unit.alliance == PlayerRelative.ENEMY
                   and not self.is_building(unit.unit_type)
            ]

            unit_content.append("🔴 敌方单位（敌方兵力）")
            if not enemy_military:
                unit_content.append("未检测到敌方兵力")
                unit_content.append("提示：敌方训练单位后刷新查看详情")
            else:
                enemy_unit_counts = {}
                for unit in enemy_military:
                    unit_name = self.get_unit_type_name(unit.unit_type)
                    enemy_unit_counts[unit_name] = enemy_unit_counts.get(unit_name, 0) + 1

                unit_content.append("【敌方兵力统计】")
                for name, count in sorted(enemy_unit_counts.items()):
                    unit_content.append(f"• {name}: {count}个")

                unit_content.append("\n【敌方兵力详情（含状态和Tag）】")
                for idx, unit in enumerate(enemy_military, 1):
                    unit_tag = unit.tag
                    unit_type_id = unit.unit_type
                    current_health = unit.health
                    max_health = unit.health_ratio
                    order_id = [unit.order_id_0, unit.order_id_1]
                    is_selected = unit.is_selected

                    calc_max_health = self.calculate_max_health(current_health, max_health)
                    unit_name = self.get_unit_type_name(unit_type_id)
                    unit_work_status = "空闲" if unit.order_length == 0 else self.get_unit_status(order_id)
                    selected_str = "（已选中）" if is_selected else ""

                    unit_content.append(
                        f"{idx}. {unit_name} | Tag: {unit_tag} | 生命值: {current_health}/{calc_max_health} | "
                        f"状态: {unit_work_status} | {selected_str}"
                    )

            unit_content_str = "\n".join(unit_content)
            self.units_text.insert(tk.END, unit_content_str + "\n")
            self.current_units = unit_content_str

        except Exception as e:
            stack_info = traceback.format_exc()
            error_msg = f"获取单位信息出错: {str(e)}\n完整追溯:\n{stack_info}"
            self.units_text.insert(tk.END, error_msg + "\n")
            self.current_units = f"获取单位信息出错: {str(e)}"
            logging.error(error_msg)

        self._toggle_text_state(self.units_text, tk.DISABLED)

    def on_exit(self):
        """退出程序"""
        with self.lock:
            self.game_running = False
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = SC2StatusMonitor(root)
    try:
        root.mainloop()
    except KeyboardInterrupt:
        app.on_exit()
    except Exception as e:
        stack_info = traceback.format_exc()
        error_msg = f"主线程异常: {str(e)}\n完整追溯:\n{stack_info}"
        logging.error(error_msg)
        messagebox.showerror("致命错误", error_msg)
