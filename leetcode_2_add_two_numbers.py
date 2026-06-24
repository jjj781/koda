# LeetCode 2. Add Two Numbers (两数相加)
# https://leetcode.cn/problems/add-two-numbers/

from typing import Optional

# 定义链表节点
class ListNode:
    def __init__(self, val=0, next=None):
        self.val = val
        self.next = next

def add_two_numbers(l1: Optional[ListNode], l2: Optional[ListNode]) -> Optional[ListNode]:
    """
    两数相加 - 使用链表表示逆序数字
    """
    # 创建哑节点，方便处理头节点
    dummy = ListNode()
    current = dummy
    carry = 0  # 进位值
    
    # 遍历两个链表，直到两者都为空且没有进位
    while l1 is not None or l2 is not None or carry != 0:
        # 获取当前位的值，如果链表已结束则为0
        val1 = l1.val if l1 is not None else 0
        val2 = l2.val if l2 is not None else 0
        
        # 计算当前位的总和
        total = val1 + val2 + carry
        
        # 计算当前位的结果和进位
        current_val = total % 10
        carry = total // 10
        
        # 创建新节点存储当前位结果
        current.next = ListNode(current_val)
        current = current.next
        
        # 移动到下一个节点
        if l1 is not None:
            l1 = l1.next
        if l2 is not None:
            l2 = l2.next
    
    # 返回哑节点的下一个节点，即结果链表的头节点
    return dummy.next

# 辅助函数：将链表转换为列表以便打印
def list_to_linked_list(arr: list) -> Optional[ListNode]:
    """将Python列表转换为链表"""
    if not arr:
        return None
    
    head = ListNode(arr[0])
    current = head
    for i in range(1, len(arr)):
        current.next = ListNode(arr[i])
        current = current.next
    
    return head

def linked_list_to_list(head: Optional[ListNode]) -> list:
    """将链表转换为Python列表"""
    result = []
    current = head
    while current is not None:
        result.append(current.val)
        current = current.next
    return result

# 测试示例
if __name__ == "__main__":
    # 示例1: 342 + 465 = 807
    print("示例1:")
    l1 = list_to_linked_list([2, 4, 3])  # 表示342
    l2 = list_to_linked_list([5, 6, 4])  # 表示465
    result = add_two_numbers(l1, l2)
    print(f"输入: l1 = [2,4,3], l2 = [5,6,4]")
    print(f"输出: {linked_list_to_list(result)}")  # 应该输出 [7,0,8]
    print()
    
    # 示例2: 0 + 0 = 0
    print("示例2:")
    l1 = list_to_linked_list([0])
    l2 = list_to_linked_list([0])
    result = add_two_numbers(l1, l2)
    print(f"输入: l1 = [0], l2 = [0]")
    print(f"输出: {linked_list_to_list(result)}")  # 应该输出 [0]
    print()
    
    # 示例3: 9999999 + 9999 = 10009998
    print("示例3 (处理进位和不同长度):")
    l1 = list_to_linked_list([9,9,9,9,9,9,9])  # 表示9999999
    l2 = list_to_linked_list([9,9,9,9])        # 表示9999
    result = add_two_numbers(l1, l2)
    print(f"输入: l1 = [9,9,9,9,9,9,9], l2 = [9,9,9,9]")
    print(f"输出: {linked_list_to_list(result)}")  # 应该输出 [8,9,9,9,0,0,0,1]
    
    # 解释输出: [8,9,9,9,0,0,0,1] 表示 10009998
    # 因为链表是逆序存储的: 8,9,9,9,0,0,0,1 -> 10009998