from openai import OpenAI
import traceback
import logging
import os

# 配置API（建议放到环境变量或配置文件中）
# deepseek_api = "sk-fb1bfa919de64af59339bf0e00824ed3"
# client = OpenAI(api_key=deepseek_api, base_url="https://api.deepseek.com")
client = OpenAI(
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
)


def get_llm_decision(
    state_description,
    chunk_callback,  # 接收每块流式内容的回调
    finish_callback=None,  # 生成完成后的回调
    error_callback=None    # 错误回调
):
    """
    流式调用大模型获取星际2决策
    :param state_description: 游戏状态快照（输入）
    :param chunk_callback: 每块内容的处理函数（参数：单块文本）
    :param finish_callback: 生成完成的通知函数
    :param error_callback: 错误处理函数（参数：错误信息）
    """
    # 优化提示词：让决策更简洁、优先级更明确
    prompt = f"""你是星际争霸2的1v1专家玩家，擅长中期运营与战术决策。
根据以下游戏状态，进行一步决策（仅决策1步）。你需要对每个兵力，以一下格式, 不用给出额外的描述：
target_id(列表，如果只有一个需要移动，那就列表里填写一个数字，注意只有一个targetid也是列表) | move_position(列表，对应前面每个单位的移动方向，从这些值里面选：上, 下, 左, 右, 左上, 右上, 左下, 右下) | construct_action(列表，对应前面每个单位是否建造什么建筑或无建筑动作，从这些值里面选：建造补给站，建造兵营，建造炼油厂，建造工程站，不建造) | 理由(列表, 对应前面每个移动或建筑的理由)
以下是游戏状态：
【当前游戏状态】
{state_description}
"""

    f"""你是星际争霸2的1v1专家玩家，擅长中期运营与战术决策。
根据以下游戏状态，你需要对每个兵力, 进行一步决策（仅决策1步）。以一下格式, 不用给出额外的描述(值得注意的是你不需要重复给出当前正在执行的工作)：
target_id(列表，如果只有一个需要移动，那就列表里填写一个数字) | target_position(列表，对应前面每个单位的移动目标，如果你只是想移动,那么从这些值里面选：上, 下, 左, 右, 左上, 右上, 左下, 右下,如果你希望他对某个目标进行移动并操作,那么请你只用给出那个目标的target_id) | 理由(列表, 对应前面每个移动的理由)
以下是游戏状态：
【当前游戏状态】
{state_description}
"""


    try:
        # 启用流式调用（stream=True）
        response = client.chat.completions.create(
            model="qwen-plus",
            messages=[
                {"role": "system", "content": "决策需贴合当前资源/兵力/建筑状态，避免空泛建议"},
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
