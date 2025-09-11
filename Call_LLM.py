from openai import OpenAI
import traceback
import logging
from get_target.test import get_target

# 配置API（建议放到环境变量或配置文件中）
deepseek_api = "sk-fb1bfa919de64af59339bf0e00824ed3"
client = OpenAI(api_key=deepseek_api, base_url="https://api.deepseek.com")


def get_llm_decision(
    state_description,
    chunk_callback,  # 接收每块流式内容的回调
    finish_callback=None,  # 生成完成后的回调
    error_callback=None,    # 错误回调
    history=None,  # 历史信息
):
    print(f"---------------------------------------------------------\n {history} \n---------------------------------------------------")
    """
    流式调用大模型获取星际2决策
    :param state_description: 游戏状态快照（输入）
    :param chunk_callback: 每块内容的处理函数（参数：单块文本）
    :param finish_callback: 生成完成的通知函数
    :param error_callback: 错误处理函数（参数：错误信息）
    """
    # 优化提示词：让决策更简洁、优先级更明确
    tar, _ = get_target(None, 0)

    print(tar)
    prompt = f"""你是星际争霸2的1v1专家玩家，擅长中期运营与战术决策。
根据以下游戏状态，你需要对每个你想对其进行操作的目标安排兵力, 进行一步决策（仅决策1步）。以以下json格式(注意所有引号都应是双引号), 不用给出额外的描述:
[
{{"target_position": 字符串，对应当前的一个目标或者要移动的方位:如果是敌方单位,则显示敌方的target_id;如果你只是想移动,那么从这些值里面选而不是用target_id：上, 下, 左, 右, 左上, 右上, 左下, 右下),
"use_target": 我方针对这个目标需要用到的target_id列表(不要总是所有目标集火一个单位,你甚至可以尝试一部分先上,然后剩下的只慢慢靠近等战术),
"reason": 理由}},
{{'target_position': ......}},
{{'target_position': ......}}...
],
以下是游戏状态：
【当前游戏状态】
{state_description}
【当前目标和分目标】
{tar}
"""

    try:
        # 启用流式调用（stream=True）
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": "决策需贴合当前资源/兵力/建筑状态.避免空泛建议. 值得注意的是,如果当前单元正在执行你需要让他执行的动作,你无需重复下指令."}
                ] +
            history +
                [
                         {"role": "user", "content": prompt}
            ],
            temperature=0.6,  # 降低随机性，让决策更稳定
            max_tokens=800,
            stream=True,  # 关键：启用流式输出
            timeout=30  # 30秒超时保护
        )

        # 迭代处理每一块返回内容
        for chunk in response:
            # 提取当前块的文本（过滤空块）
            chunk_text = chunk.choices[0].delta.content
            if chunk_text:
                chunk_callback(chunk_text)  # 调用回调，传递当前块

        # 全部生成完成后通知UI
        if finish_callback:
            finish_callback()
        logging.info("大模型流式决策生成完成")

    except Exception as e:
        # 捕获所有异常（网络错误、API错误等）
        error_msg = f"大模型调用失败：\n1. 错误原因：{str(e)}\n2. 完整日志：{traceback.format_exc()}"
        logging.error(error_msg)
        # 通知UI显示错误
        if error_callback:
            error_callback(error_msg)
