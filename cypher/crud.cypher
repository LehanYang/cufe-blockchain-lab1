// 增：插入一条测试用户节点
CREATE (u:User {uid: 999999})
RETURN u;

// 改：追加一个测试属性
MATCH (u:User {uid: 999999})
SET u.note = 'lab1-test'
RETURN u;

// 删：删除该测试节点
MATCH (u:User {uid: 999999})
DELETE u;
